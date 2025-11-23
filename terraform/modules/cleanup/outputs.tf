output "lambda_function_arn" {
  description = "ARN of the cleanup Lambda function"
  value       = aws_lambda_function.cleanup.arn
}

output "lambda_function_name" {
  description = "Name of the cleanup Lambda function"
  value       = aws_lambda_function.cleanup.function_name
}

output "grace_period_table_name" {
  description = "Name of the grace period DynamoDB table"
  value       = aws_dynamodb_table.grace_period.name
}

output "grace_period_table_arn" {
  description = "ARN of the grace period DynamoDB table"
  value       = aws_dynamodb_table.grace_period.arn
}

output "cleanup_schedule" {
  description = "CloudWatch Events schedule for cleanup"
  value       = var.cleanup_schedule
}

output "cleanup_config_parameter" {
  description = "SSM parameter name for cleanup configuration"
  value       = aws_ssm_parameter.cleanup_config.name
}
