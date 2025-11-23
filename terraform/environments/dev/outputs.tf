output "sns_topic_arn" {
  description = "SNS topic ARN for notifications"
  value       = module.budget.sns_topic_arn
}

output "resource_inventory_table" {
  description = "DynamoDB resource inventory table name"
  value       = module.budget.resource_inventory_table_name
}

output "cleanup_lambda_function" {
  description = "Cleanup Lambda function name"
  value       = module.cleanup.lambda_function_name
}

output "budget_name" {
  description = "AWS Budget name"
  value       = module.budget.budget_name
}

output "monthly_budget_limit" {
  description = "Monthly budget limit in USD"
  value       = module.budget.monthly_budget_limit
}

output "resource_limits" {
  description = "Resource limits configuration"
  value       = module.budget.resource_limits
}

output "cleanup_schedule" {
  description = "Cleanup schedule expression"
  value       = module.cleanup.cleanup_schedule
}
