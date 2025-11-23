terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

locals {
  common_tags = merge(
    var.tags,
    {
      Environment = var.environment
      Project     = var.project_name
      ManagedBy   = "Terraform"
      Module      = "cleanup"
    }
  )

  lambda_name = "${var.project_name}-${var.environment}-cleanup"
}

# DynamoDB table for grace period tracking
resource "aws_dynamodb_table" "grace_period" {
  name           = "${var.project_name}-${var.environment}-cleanup-grace"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "resource_id"

  attribute {
    name = "resource_id"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  tags = local.common_tags
}

# Package Lambda function
data "archive_file" "cleanup_lambda" {
  type        = "zip"
  source_file = "${path.module}/lambda/cleanup_handler.py"
  output_path = "${path.module}/lambda/cleanup_handler.zip"
}

# IAM role for Lambda
resource "aws_iam_role" "cleanup_lambda" {
  name = "${local.lambda_name}-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = local.common_tags
}

# Lambda basic execution policy
resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.cleanup_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# IAM policy for resource cleanup
resource "aws_iam_policy" "cleanup_permissions" {
  name        = "${local.lambda_name}-permissions"
  description = "Permissions for cleanup Lambda function"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      # DynamoDB access
      {
        Effect = "Allow"
        Action = [
          "dynamodb:Query",
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem"
        ]
        Resource = [
          var.resource_inventory_table_arn,
          "${var.resource_inventory_table_arn}/index/*",
          aws_dynamodb_table.grace_period.arn
        ]
      },
      # EC2 cleanup
      {
        Effect = "Allow"
        Action = [
          "ec2:DescribeInstances",
          "ec2:TerminateInstances",
          "ec2:DescribeVolumes",
          "ec2:DeleteVolume",
          "ec2:DescribeSnapshots",
          "ec2:DeleteSnapshot",
          "ec2:DescribeTags"
        ]
        Resource = "*"
      },
      # RDS cleanup
      {
        Effect = "Allow"
        Action = [
          "rds:DescribeDBInstances",
          "rds:DeleteDBInstance",
          "rds:DescribeDBClusters",
          "rds:DeleteDBCluster"
        ]
        Resource = "*"
      },
      # S3 cleanup
      {
        Effect = "Allow"
        Action = [
          "s3:ListBucket",
          "s3:DeleteBucket",
          "s3:DeleteObject",
          "s3:DeleteObjectVersion"
        ]
        Resource = "*"
      },
      # DynamoDB table cleanup
      {
        Effect = "Allow"
        Action = [
          "dynamodb:DescribeTable",
          "dynamodb:DeleteTable"
        ]
        Resource = "*"
      },
      # Lambda cleanup
      {
        Effect = "Allow"
        Action = [
          "lambda:ListFunctions",
          "lambda:DeleteFunction"
        ]
        Resource = "*"
      },
      # ECS cleanup
      {
        Effect = "Allow"
        Action = [
          "ecs:ListClusters",
          "ecs:DeleteCluster",
          "ecs:ListServices",
          "ecs:DeleteService",
          "ecs:UpdateService"
        ]
        Resource = "*"
      },
      # CloudWatch metrics
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:GetMetricStatistics",
          "cloudwatch:PutMetricData"
        ]
        Resource = "*"
      },
      # SNS for notifications
      {
        Effect = "Allow"
        Action = [
          "sns:Publish"
        ]
        Resource = var.sns_topic_arn
      }
    ]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "cleanup_permissions" {
  role       = aws_iam_role.cleanup_lambda.name
  policy_arn = aws_iam_policy.cleanup_permissions.arn
}

# Lambda function
resource "aws_lambda_function" "cleanup" {
  filename         = data.archive_file.cleanup_lambda.output_path
  function_name    = local.lambda_name
  role            = aws_iam_role.cleanup_lambda.arn
  handler         = "cleanup_handler.lambda_handler"
  source_code_hash = data.archive_file.cleanup_lambda.output_base64sha256
  runtime         = "python3.11"
  timeout         = var.lambda_timeout
  memory_size     = var.lambda_memory

  environment {
    variables = {
      INVENTORY_TABLE_NAME    = var.resource_inventory_table_name
      GRACE_PERIOD_TABLE_NAME = aws_dynamodb_table.grace_period.name
      SNS_TOPIC_ARN          = var.sns_topic_arn
      GRACE_PERIOD_MINUTES   = var.grace_period_minutes
      DRY_RUN                = var.dry_run
      ENVIRONMENT            = var.environment
    }
  }

  tags = local.common_tags
}

# CloudWatch Log Group
resource "aws_cloudwatch_log_group" "cleanup_lambda" {
  name              = "/aws/lambda/${local.lambda_name}"
  retention_in_days = 14

  tags = local.common_tags
}

# EventBridge rule for scheduled execution
resource "aws_cloudwatch_event_rule" "cleanup_schedule" {
  name                = "${local.lambda_name}-schedule"
  description         = "Trigger cleanup Lambda on schedule"
  schedule_expression = var.cleanup_schedule
  is_enabled          = var.enable_cleanup

  tags = local.common_tags
}

# EventBridge target
resource "aws_cloudwatch_event_target" "cleanup_lambda" {
  rule      = aws_cloudwatch_event_rule.cleanup_schedule.name
  target_id = "cleanup-lambda"
  arn       = aws_lambda_function.cleanup.arn
}

# Lambda permission for EventBridge
resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.cleanup.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.cleanup_schedule.arn
}

# CloudWatch alarms for cleanup failures
resource "aws_cloudwatch_metric_alarm" "cleanup_failures" {
  alarm_name          = "${local.lambda_name}-failures"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "DeletionFailures"
  namespace           = "AgentScaffolding/Cleanup"
  period              = 3600
  statistic           = "Sum"
  threshold           = 5
  alarm_description   = "Alert on cleanup failures"
  alarm_actions       = [var.sns_topic_arn]

  dimensions = {
    Environment = var.environment
  }

  tags = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "cleanup_errors" {
  alarm_name          = "${local.lambda_name}-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 3600
  statistic           = "Sum"
  threshold           = 3
  alarm_description   = "Alert on Lambda errors"
  alarm_actions       = [var.sns_topic_arn]

  dimensions = {
    FunctionName = aws_lambda_function.cleanup.function_name
  }

  tags = local.common_tags
}

# SSM parameter for cleanup configuration
resource "aws_ssm_parameter" "cleanup_config" {
  name        = "/${var.project_name}/${var.environment}/cleanup-config"
  description = "Cleanup configuration"
  type        = "String"
  value = jsonencode({
    grace_period_minutes    = var.grace_period_minutes
    dry_run                = var.dry_run
    resource_types         = var.resource_types_to_cleanup
    excluded_tags          = var.excluded_resource_tags
    schedule               = var.cleanup_schedule
  })

  tags = local.common_tags
}
