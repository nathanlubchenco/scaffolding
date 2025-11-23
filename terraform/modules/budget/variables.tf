variable "monthly_limit" {
  description = "Monthly budget limit in USD"
  type        = number
  default     = 100
  validation {
    condition     = var.monthly_limit > 0
    error_message = "Monthly limit must be greater than 0"
  }
}

variable "alert_thresholds" {
  description = "Budget alert thresholds as percentages (e.g., [50, 80, 90, 100])"
  type        = list(number)
  default     = [50, 80, 90, 100]
  validation {
    condition = alltrue([
      for threshold in var.alert_thresholds : threshold > 0 && threshold <= 100
    ])
    error_message = "Alert thresholds must be between 0 and 100"
  }
}

variable "notification_emails" {
  description = "Email addresses for budget alerts"
  type        = list(string)
  validation {
    condition = alltrue([
      for email in var.notification_emails : can(regex("^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$", email))
    ])
    error_message = "All notification emails must be valid email addresses"
  }
}

variable "resource_limits" {
  description = "Limits on resource counts by type"
  type = object({
    ec2_instances  = number
    rds_instances  = number
    ebs_volumes    = number
    max_storage_gb = number
  })
  default = {
    ec2_instances  = 5
    rds_instances  = 2
    ebs_volumes    = 10
    max_storage_gb = 100
  }
}

variable "allowed_instance_types" {
  description = "Whitelist of allowed EC2 instance types"
  type        = list(string)
  default     = ["t3.micro", "t3.small", "t4g.micro", "t4g.small"]
}

variable "auto_cleanup_enabled" {
  description = "Enable automatic cleanup of expired resources"
  type        = bool
  default     = true
}

variable "default_ttl_hours" {
  description = "Default time-to-live for resources in hours"
  type        = number
  default     = 24
  validation {
    condition     = var.default_ttl_hours > 0 && var.default_ttl_hours <= 720
    error_message = "TTL must be between 1 hour and 30 days (720 hours)"
  }
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  validation {
    condition     = contains(["dev", "staging", "prod", "local"], var.environment)
    error_message = "Environment must be one of: dev, staging, prod, local"
  }
}

variable "project_name" {
  description = "Project name for tagging"
  type        = string
  default     = "agent-scaffolding"
}

variable "tags" {
  description = "Additional tags to apply to resources"
  type        = map(string)
  default     = {}
}

variable "sns_topic_arn" {
  description = "Existing SNS topic ARN for notifications (optional)"
  type        = string
  default     = ""
}

variable "enable_cost_anomaly_detection" {
  description = "Enable AWS Cost Anomaly Detection"
  type        = bool
  default     = true
}

variable "currency" {
  description = "Currency for budget (USD, EUR, etc.)"
  type        = string
  default     = "USD"
}
