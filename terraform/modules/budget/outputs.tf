output "sns_topic_arn" {
  description = "ARN of the SNS topic for budget alerts"
  value       = var.sns_topic_arn == "" ? aws_sns_topic.budget_alerts[0].arn : var.sns_topic_arn
}

output "budget_name" {
  description = "Name of the AWS Budget"
  value       = aws_budgets_budget.monthly.name
}

output "resource_inventory_table_name" {
  description = "Name of the DynamoDB table for resource inventory"
  value       = aws_dynamodb_table.resource_inventory.name
}

output "resource_inventory_table_arn" {
  description = "ARN of the DynamoDB table for resource inventory"
  value       = aws_dynamodb_table.resource_inventory.arn
}

output "resource_inventory_stream_arn" {
  description = "ARN of the DynamoDB stream for resource inventory"
  value       = aws_dynamodb_table.resource_inventory.stream_arn
}

output "resource_limits_parameter" {
  description = "SSM parameter name for resource limits"
  value       = aws_ssm_parameter.resource_limits.name
}

output "budget_config_parameter" {
  description = "SSM parameter name for budget configuration"
  value       = aws_ssm_parameter.budget_config.name
}

output "cost_monitor_arn" {
  description = "ARN of the Cost Anomaly Monitor"
  value       = var.enable_cost_anomaly_detection ? aws_ce_anomaly_monitor.cost_monitor[0].arn : null
}

output "monthly_budget_limit" {
  description = "Monthly budget limit in currency units"
  value       = var.monthly_limit
}

output "resource_limits" {
  description = "Resource limits configuration"
  value       = var.resource_limits
}

output "allowed_instance_types" {
  description = "Whitelist of allowed EC2 instance types"
  value       = var.allowed_instance_types
}

output "default_ttl_hours" {
  description = "Default TTL for resources in hours"
  value       = var.default_ttl_hours
}
