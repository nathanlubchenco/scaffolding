# Budget Module

Comprehensive budget management and cost control module for AWS infrastructure.

## Features

- Monthly budget tracking with configurable limits
- Multi-threshold alerting (e.g., 50%, 80%, 90%, 100%)
- Email notifications via SNS
- Cost anomaly detection
- Resource inventory tracking with DynamoDB
- TTL-based resource cleanup support
- Resource limits enforcement
- CloudWatch billing alarms

## Usage

```hcl
module "budget_control" {
  source = "../../modules/budget"

  environment     = "dev"
  project_name    = "agent-scaffolding"
  monthly_limit   = 100

  alert_thresholds = [50, 80, 90, 100]

  notification_emails = [
    "team@example.com",
    "alerts@example.com"
  ]

  resource_limits = {
    ec2_instances  = 5
    rds_instances  = 2
    ebs_volumes    = 10
    max_storage_gb = 100
  }

  allowed_instance_types = ["t3.micro", "t3.small", "t4g.micro"]

  auto_cleanup_enabled = true
  default_ttl_hours    = 24

  enable_cost_anomaly_detection = true

  tags = {
    Team = "Platform"
    CostCenter = "Engineering"
  }
}
```

## Components

### 1. AWS Budget
- Tracks monthly costs against configured limit
- Sends notifications at specified thresholds
- Includes both actual and forecasted spend alerts

### 2. SNS Topic
- Central notification hub for all budget alerts
- Email subscriptions for team members
- Encrypted with KMS

### 3. Cost Anomaly Detection
- Monitors for unusual spending patterns
- Daily anomaly reports
- Alerts on significant cost increases

### 4. Resource Inventory (DynamoDB)
- Tracks all created resources
- Stores expiry times (TTL)
- Enables cleanup automation
- Provides audit trail

### 5. CloudWatch Alarms
- Monitors billing metrics
- Alerts at 90% of budget
- Faster notification than AWS Budgets

### 6. SSM Parameters
- Stores resource limits for runtime checking
- Accessible by Lambda functions and applications
- Centralized configuration

## Variables

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|----------|
| monthly_limit | Monthly budget limit in USD | number | 100 | yes |
| alert_thresholds | Budget alert thresholds as percentages | list(number) | [50, 80, 90, 100] | no |
| notification_emails | Email addresses for alerts | list(string) | - | yes |
| resource_limits | Limits on resource counts | object | see below | no |
| allowed_instance_types | Whitelist of EC2 instance types | list(string) | ["t3.micro", ...] | no |
| auto_cleanup_enabled | Enable automatic cleanup | bool | true | no |
| default_ttl_hours | Default TTL in hours | number | 24 | no |
| environment | Environment name | string | - | yes |
| project_name | Project name | string | "agent-scaffolding" | no |

### Resource Limits Object

```hcl
resource_limits = {
  ec2_instances  = 5      # Max EC2 instances
  rds_instances  = 2      # Max RDS instances
  ebs_volumes    = 10     # Max EBS volumes
  max_storage_gb = 100    # Max GB per volume
}
```

## Outputs

| Name | Description |
|------|-------------|
| sns_topic_arn | ARN of the SNS topic |
| budget_name | Name of the AWS Budget |
| resource_inventory_table_name | DynamoDB table name |
| resource_inventory_stream_arn | DynamoDB stream ARN |
| resource_limits_parameter | SSM parameter for limits |
| monthly_budget_limit | Configured budget limit |

## Resource Tracking

The module creates a DynamoDB table to track all resources:

```python
# Example: Record resource creation
import boto3
from datetime import datetime, timedelta

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('agent-scaffolding-dev-resource-inventory')

# When creating a resource
table.put_item(Item={
    'resource_id': 'i-1234567890abcdef0',
    'resource_type': 'ec2:instance',
    'environment': 'dev',
    'created_at': int(datetime.utcnow().timestamp()),
    'expiry_time': int((datetime.utcnow() + timedelta(hours=24)).timestamp()),
    'ttl': int((datetime.utcnow() + timedelta(hours=48)).timestamp()),  # DynamoDB TTL
    'tags': {
        'Name': 'test-instance',
        'Owner': 'agent',
        'Purpose': 'verification'
    },
    'metadata': {
        'instance_type': 't3.micro',
        'estimated_hourly_cost': 0.0104
    }
})
```

## Cost Estimation

Before creating resources, check against budget:

```python
import boto3
import json

ssm = boto3.client('ssm')

# Get budget configuration
response = ssm.get_parameter(
    Name='/agent-scaffolding/dev/budget-config'
)
budget_config = json.loads(response['Parameter']['Value'])

# Get current spend from CloudWatch
cloudwatch = boto3.client('cloudwatch')
# ... check current spend ...

# Ensure: current_spend + estimated_cost < monthly_limit
```

## Cleanup Integration

The resource inventory supports automatic cleanup:

1. Resources are tagged with `expiry_time`
2. Cleanup Lambda queries the `ExpiryIndex` GSI
3. Expired resources are identified and deleted
4. DynamoDB TTL automatically removes old records

See the `cleanup` module for the Lambda implementation.

## Best Practices

1. **Set Conservative Limits**: Start with lower limits and increase as needed
2. **Multiple Email Recipients**: Include both team and individual alerts
3. **Enable Anomaly Detection**: Catches unexpected cost spikes
4. **Tag Everything**: Ensure all resources have required tags
5. **Monitor Regularly**: Review budget reports weekly
6. **Test Alerts**: Verify notifications work before production use

## LocalStack Support

When using LocalStack, some features are not available:
- AWS Budgets (not supported)
- Cost Anomaly Detection (not supported)
- CloudWatch Billing metrics (limited)

For local testing, focus on:
- DynamoDB resource inventory
- SNS notifications (basic testing)
- SSM parameters

## Security Considerations

- SNS topic is encrypted with KMS
- DynamoDB has encryption at rest enabled
- Point-in-time recovery enabled for audit trail
- Email subscriptions require confirmation
- Budget data filtered by tags to isolate environments

## Troubleshooting

### Budget not tracking costs

Check that resources have the correct tags:
```hcl
tags = {
  Environment = "dev"
  Project     = "agent-scaffolding"
}
```

### Email notifications not received

1. Check SNS subscription confirmation emails
2. Verify email addresses in variable
3. Check SNS topic policy allows AWS Budgets to publish

### DynamoDB table access denied

Ensure IAM roles have permissions:
```json
{
  "Effect": "Allow",
  "Action": [
    "dynamodb:PutItem",
    "dynamodb:GetItem",
    "dynamodb:Query",
    "dynamodb:Scan"
  ],
  "Resource": "arn:aws:dynamodb:*:*:table/*-resource-inventory"
}
```

## Examples

See `../../examples/budget/` for complete examples.
