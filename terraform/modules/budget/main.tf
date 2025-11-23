terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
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
      Module      = "budget"
    }
  )
}

# SNS Topic for budget alerts
resource "aws_sns_topic" "budget_alerts" {
  count = var.sns_topic_arn == "" ? 1 : 0

  name              = "${var.project_name}-${var.environment}-budget-alerts"
  display_name      = "Budget Alerts for ${var.project_name}"
  kms_master_key_id = aws_kms_key.budget_sns[0].id

  tags = local.common_tags
}

# KMS key for SNS encryption
resource "aws_kms_key" "budget_sns" {
  count = var.sns_topic_arn == "" ? 1 : 0

  description             = "KMS key for budget SNS topic encryption"
  deletion_window_in_days = 10
  enable_key_rotation     = true

  tags = local.common_tags
}

resource "aws_kms_alias" "budget_sns" {
  count = var.sns_topic_arn == "" ? 1 : 0

  name          = "alias/${var.project_name}-${var.environment}-budget-sns"
  target_key_id = aws_kms_key.budget_sns[0].key_id
}

# SNS Topic Policy
resource "aws_sns_topic_policy" "budget_alerts" {
  count = var.sns_topic_arn == "" ? 1 : 0

  arn = aws_sns_topic.budget_alerts[0].arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AWSBudgetsSNSPublishingPermissions"
        Effect = "Allow"
        Principal = {
          Service = "budgets.amazonaws.com"
        }
        Action   = "SNS:Publish"
        Resource = aws_sns_topic.budget_alerts[0].arn
      }
    ]
  })
}

# Email subscriptions
resource "aws_sns_topic_subscription" "budget_email" {
  count = var.sns_topic_arn == "" ? length(var.notification_emails) : 0

  topic_arn = aws_sns_topic.budget_alerts[0].arn
  protocol  = "email"
  endpoint  = var.notification_emails[count.index]
}

# AWS Budget
resource "aws_budgets_budget" "monthly" {
  name              = "${var.project_name}-${var.environment}-monthly-budget"
  budget_type       = "COST"
  limit_amount      = var.monthly_limit
  limit_unit        = var.currency
  time_unit         = "MONTHLY"
  time_period_start = "2025-01-01_00:00"

  cost_filter {
    name = "TagKeyValue"
    values = [
      "Environment$${var.environment}",
      "Project$${var.project_name}"
    ]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.sns_topic_arn == "" ? [] : var.notification_emails
    subscriber_sns_topic_arns  = var.sns_topic_arn == "" ? [aws_sns_topic.budget_alerts[0].arn] : [var.sns_topic_arn]
  }

  dynamic "notification" {
    for_each = var.alert_thresholds

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = var.sns_topic_arn == "" ? [] : var.notification_emails
      subscriber_sns_topic_arns  = var.sns_topic_arn == "" ? [aws_sns_topic.budget_alerts[0].arn] : [var.sns_topic_arn]
    }
  }

  # Forecasted notifications
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.sns_topic_arn == "" ? [] : var.notification_emails
    subscriber_sns_topic_arns  = var.sns_topic_arn == "" ? [aws_sns_topic.budget_alerts[0].arn] : [var.sns_topic_arn]
  }

  tags = local.common_tags
}

# Cost Anomaly Detection
resource "aws_ce_anomaly_monitor" "cost_monitor" {
  count = var.enable_cost_anomaly_detection ? 1 : 0

  name              = "${var.project_name}-${var.environment}-cost-monitor"
  monitor_type      = "DIMENSIONAL"
  monitor_dimension = "SERVICE"

  tags = local.common_tags
}

resource "aws_ce_anomaly_subscription" "cost_alerts" {
  count = var.enable_cost_anomaly_detection ? 1 : 0

  name      = "${var.project_name}-${var.environment}-cost-alerts"
  frequency = "DAILY"

  monitor_arn_list = [
    aws_ce_anomaly_monitor.cost_monitor[0].arn
  ]

  subscriber {
    type    = "SNS"
    address = var.sns_topic_arn == "" ? aws_sns_topic.budget_alerts[0].arn : var.sns_topic_arn
  }

  threshold_expression {
    dimension {
      key           = "ANOMALY_TOTAL_IMPACT_ABSOLUTE"
      values        = ["10"]
      match_options = ["GREATER_THAN_OR_EQUAL"]
    }
  }

  tags = local.common_tags
}

# DynamoDB table for resource tracking
resource "aws_dynamodb_table" "resource_inventory" {
  name           = "${var.project_name}-${var.environment}-resource-inventory"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "resource_id"
  range_key      = "resource_type"
  stream_enabled = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  attribute {
    name = "resource_id"
    type = "S"
  }

  attribute {
    name = "resource_type"
    type = "S"
  }

  attribute {
    name = "expiry_time"
    type = "N"
  }

  attribute {
    name = "environment"
    type = "S"
  }

  global_secondary_index {
    name            = "ExpiryIndex"
    hash_key        = "environment"
    range_key       = "expiry_time"
    projection_type = "ALL"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = local.common_tags
}

# CloudWatch metric for budget utilization
resource "aws_cloudwatch_metric_alarm" "budget_utilization" {
  alarm_name          = "${var.project_name}-${var.environment}-budget-utilization"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "EstimatedCharges"
  namespace           = "AWS/Billing"
  period              = 21600 # 6 hours
  statistic           = "Maximum"
  threshold           = var.monthly_limit * 0.9
  alarm_description   = "Alert when approaching budget limit"
  alarm_actions       = var.sns_topic_arn == "" ? [aws_sns_topic.budget_alerts[0].arn] : [var.sns_topic_arn]

  dimensions = {
    Currency = var.currency
  }

  tags = local.common_tags
}

# Service Control Policy for resource limits (requires Organizations)
# This is a template - actual implementation depends on AWS Organizations setup
resource "aws_organizations_policy" "resource_limits" {
  count = var.environment == "prod" ? 0 : 1

  name        = "${var.project_name}-${var.environment}-resource-limits"
  description = "Enforce resource limits for ${var.environment}"
  type        = "SERVICE_CONTROL_POLICY"

  content = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "DenyExpensiveInstanceTypes"
        Effect = "Deny"
        Action = [
          "ec2:RunInstances"
        ]
        Resource = "arn:aws:ec2:*:*:instance/*"
        Condition = {
          StringNotEquals = {
            "ec2:InstanceType" = var.allowed_instance_types
          }
        }
      },
      {
        Sid    = "DenyExcessiveEBSVolumes"
        Effect = "Deny"
        Action = [
          "ec2:CreateVolume"
        ]
        Resource = "*"
        Condition = {
          NumericGreaterThan = {
            "ec2:VolumeSize" = var.resource_limits.max_storage_gb
          }
        }
      }
    ]
  })
}

# Output resource limits as SSM parameters for runtime checking
resource "aws_ssm_parameter" "resource_limits" {
  name        = "/${var.project_name}/${var.environment}/resource-limits"
  description = "Resource limits configuration"
  type        = "String"
  value = jsonencode({
    ec2_instances        = var.resource_limits.ec2_instances
    rds_instances        = var.resource_limits.rds_instances
    ebs_volumes          = var.resource_limits.ebs_volumes
    max_storage_gb       = var.resource_limits.max_storage_gb
    allowed_instances    = var.allowed_instance_types
    default_ttl_hours    = var.default_ttl_hours
    auto_cleanup_enabled = var.auto_cleanup_enabled
  })

  tags = local.common_tags
}

resource "aws_ssm_parameter" "budget_config" {
  name        = "/${var.project_name}/${var.environment}/budget-config"
  description = "Budget configuration"
  type        = "String"
  value = jsonencode({
    monthly_limit     = var.monthly_limit
    alert_thresholds  = var.alert_thresholds
    currency          = var.currency
    notification_emails = var.notification_emails
  })

  tags = local.common_tags
}
