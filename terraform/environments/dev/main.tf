terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket = "agent-scaffolding-terraform-state"
    key    = "dev/terraform.tfstate"
    region = "us-east-1"
    # Uncomment for LocalStack
    # endpoint                    = "http://localhost:4566"
    # skip_credentials_validation = true
    # skip_metadata_api_check     = true
    # force_path_style            = true
  }
}

provider "aws" {
  region = var.aws_region

  # Uncomment for LocalStack
  # endpoints {
  #   s3         = "http://localhost:4566"
  #   dynamodb   = "http://localhost:4566"
  #   lambda     = "http://localhost:4566"
  #   sns        = "http://localhost:4566"
  #   iam        = "http://localhost:4566"
  #   ec2        = "http://localhost:4566"
  #   rds        = "http://localhost:4566"
  # }
  #
  # skip_credentials_validation = true
  # skip_metadata_api_check     = true
  # skip_requesting_account_id  = true
}

locals {
  environment  = "dev"
  project_name = "agent-scaffolding"

  common_tags = {
    Environment = local.environment
    Project     = local.project_name
    ManagedBy   = "Terraform"
    Owner       = var.owner
  }
}

# Budget and cost control module
module "budget" {
  source = "../../modules/budget"

  environment  = local.environment
  project_name = local.project_name

  monthly_limit     = var.budget_limit_usd
  alert_thresholds  = [50, 75, 90, 100]
  notification_emails = var.budget_alert_emails

  resource_limits = {
    ec2_instances  = 5
    rds_instances  = 2
    ebs_volumes    = 10
    max_storage_gb = 100
  }

  allowed_instance_types = ["t3.micro", "t3.small", "t4g.micro", "t4g.small"]

  auto_cleanup_enabled = true
  default_ttl_hours    = 24

  enable_cost_anomaly_detection = true

  tags = local.common_tags
}

# Cleanup module for TTL-based resource cleanup
module "cleanup" {
  source = "../../modules/cleanup"

  environment  = local.environment
  project_name = local.project_name

  resource_inventory_table_name = module.budget.resource_inventory_table_name
  resource_inventory_table_arn  = module.budget.resource_inventory_table_arn
  sns_topic_arn                = module.budget.sns_topic_arn

  cleanup_schedule      = "rate(1 hour)"
  grace_period_minutes  = 15
  dry_run              = var.cleanup_dry_run
  enable_cleanup       = true

  resource_types_to_cleanup = [
    "ec2:instance",
    "ec2:volume",
    "ec2:snapshot",
    "rds:instance",
    "s3:bucket",
    "dynamodb:table"
  ]

  excluded_resource_tags = {
    "Permanent" = "true"
  }

  tags = local.common_tags
}

# Networking module (future implementation)
# module "networking" {
#   source = "../../modules/networking"
#
#   environment  = local.environment
#   project_name = local.project_name
#   vpc_cidr     = "10.0.0.0/16"
#
#   tags = local.common_tags
# }

# Compute module (future implementation)
# module "compute" {
#   source = "../../modules/compute"
#
#   environment  = local.environment
#   project_name = local.project_name
#
#   vpc_id     = module.networking.vpc_id
#   subnet_ids = module.networking.private_subnet_ids
#
#   tags = local.common_tags
# }
