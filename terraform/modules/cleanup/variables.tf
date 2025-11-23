variable "environment" {
  description = "Environment name"
  type        = string
}

variable "project_name" {
  description = "Project name"
  type        = string
  default     = "agent-scaffolding"
}

variable "resource_inventory_table_name" {
  description = "Name of the DynamoDB table containing resource inventory"
  type        = string
}

variable "resource_inventory_table_arn" {
  description = "ARN of the DynamoDB table containing resource inventory"
  type        = string
}

variable "sns_topic_arn" {
  description = "SNS topic ARN for cleanup notifications"
  type        = string
}

variable "cleanup_schedule" {
  description = "CloudWatch Events schedule expression for cleanup (default: hourly)"
  type        = string
  default     = "rate(1 hour)"
}

variable "grace_period_minutes" {
  description = "Grace period before deletion in minutes (warning time)"
  type        = number
  default     = 15
}

variable "dry_run" {
  description = "Enable dry-run mode (log what would be deleted, but don't delete)"
  type        = bool
  default     = false
}

variable "enable_cleanup" {
  description = "Enable/disable the cleanup Lambda function"
  type        = bool
  default     = true
}

variable "lambda_timeout" {
  description = "Lambda function timeout in seconds"
  type        = number
  default     = 300
}

variable "lambda_memory" {
  description = "Lambda function memory in MB"
  type        = number
  default     = 512
}

variable "resource_types_to_cleanup" {
  description = "List of resource types to clean up"
  type        = list(string)
  default = [
    "ec2:instance",
    "ec2:volume",
    "ec2:snapshot",
    "rds:instance",
    "s3:bucket",
    "dynamodb:table",
    "lambda:function",
    "ecs:cluster",
    "ecs:service"
  ]
}

variable "excluded_resource_tags" {
  description = "Resources with these tags will not be cleaned up"
  type        = map(string)
  default = {
    "Permanent" = "true"
  }
}

variable "tags" {
  description = "Additional tags"
  type        = map(string)
  default     = {}
}
