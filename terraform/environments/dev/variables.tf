variable "aws_region" {
  description = "AWS region for resources"
  type        = string
  default     = "us-east-1"
}

variable "budget_limit_usd" {
  description = "Monthly budget limit in USD"
  type        = number
  default     = 50
}

variable "budget_alert_emails" {
  description = "Email addresses for budget alerts"
  type        = list(string)
}

variable "cleanup_dry_run" {
  description = "Enable dry-run mode for cleanup (testing)"
  type        = bool
  default     = false
}

variable "owner" {
  description = "Owner of the resources"
  type        = string
  default     = "agent-team"
}
