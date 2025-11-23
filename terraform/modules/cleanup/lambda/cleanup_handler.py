"""
Resource cleanup Lambda function.

This function:
1. Queries DynamoDB for expired resources
2. Checks grace period and active connections
3. Sends warning notifications
4. Deletes expired resources
5. Updates inventory and logs metrics
"""

import os
import json
import boto3
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import logging

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# AWS clients
dynamodb = boto3.resource('dynamodb')
ec2 = boto3.client('ec2')
rds = boto3.client('rds')
s3 = boto3.client('s3')
sns = boto3.client('sns')
cloudwatch = boto3.client('cloudwatch')

# Environment variables
INVENTORY_TABLE_NAME = os.environ['INVENTORY_TABLE_NAME']
SNS_TOPIC_ARN = os.environ['SNS_TOPIC_ARN']
GRACE_PERIOD_MINUTES = int(os.environ.get('GRACE_PERIOD_MINUTES', '15'))
DRY_RUN = os.environ.get('DRY_RUN', 'false').lower() == 'true'
ENVIRONMENT = os.environ['ENVIRONMENT']

# Grace period tracking table
GRACE_PERIOD_TABLE_NAME = os.environ.get('GRACE_PERIOD_TABLE_NAME', '')


def lambda_handler(event, context):
    """Main Lambda handler"""
    logger.info(f"Starting cleanup run (dry_run={DRY_RUN})")

    try:
        # Find expired resources
        expired_resources = find_expired_resources()
        logger.info(f"Found {len(expired_resources)} expired resources")

        if not expired_resources:
            logger.info("No expired resources to clean up")
            return {
                'statusCode': 200,
                'body': json.dumps({'message': 'No resources to clean up'})
            }

        # Check grace period
        resources_to_delete = []
        resources_in_grace = []

        for resource in expired_resources:
            if should_delete_now(resource):
                resources_to_delete.append(resource)
            else:
                resources_in_grace.append(resource)
                send_warning_notification(resource)

        logger.info(f"Resources to delete: {len(resources_to_delete)}")
        logger.info(f"Resources in grace period: {len(resources_in_grace)}")

        # Delete resources
        deleted_count = 0
        failed_count = 0

        for resource in resources_to_delete:
            try:
                if delete_resource(resource):
                    deleted_count += 1
                    update_inventory(resource, 'deleted')
                else:
                    failed_count += 1
                    update_inventory(resource, 'deletion_failed')
            except Exception as e:
                logger.error(f"Failed to delete {resource['resource_id']}: {str(e)}")
                failed_count += 1

        # Send summary notification
        send_summary_notification(deleted_count, failed_count, len(resources_in_grace))

        # Record metrics
        record_metrics(deleted_count, failed_count, len(resources_in_grace))

        return {
            'statusCode': 200,
            'body': json.dumps({
                'deleted': deleted_count,
                'failed': failed_count,
                'grace_period': len(resources_in_grace),
                'dry_run': DRY_RUN
            })
        }

    except Exception as e:
        logger.error(f"Cleanup failed: {str(e)}", exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }


def find_expired_resources() -> List[Dict]:
    """Query DynamoDB for expired resources"""
    table = dynamodb.Table(INVENTORY_TABLE_NAME)

    current_time = int(datetime.utcnow().timestamp())

    try:
        # Query using the ExpiryIndex GSI
        response = table.query(
            IndexName='ExpiryIndex',
            KeyConditionExpression='environment = :env AND expiry_time < :now',
            ExpressionAttributeValues={
                ':env': ENVIRONMENT,
                ':now': current_time
            }
        )

        return response.get('Items', [])

    except Exception as e:
        logger.error(f"Failed to query expired resources: {str(e)}")
        return []


def should_delete_now(resource: Dict) -> bool:
    """Check if resource should be deleted now or needs grace period"""

    # Check if resource has permanent tag
    resource_tags = resource.get('tags', {})
    if resource_tags.get('Permanent') == 'true':
        logger.info(f"Skipping permanent resource: {resource['resource_id']}")
        return False

    # Check if grace period has been set
    if GRACE_PERIOD_TABLE_NAME:
        grace_table = dynamodb.Table(GRACE_PERIOD_TABLE_NAME)

        try:
            grace_response = grace_table.get_item(
                Key={'resource_id': resource['resource_id']}
            )

            if 'Item' in grace_response:
                warning_time = grace_response['Item']['warning_sent_at']
                grace_expiry = warning_time + (GRACE_PERIOD_MINUTES * 60)

                if int(datetime.utcnow().timestamp()) < grace_expiry:
                    logger.info(f"Resource in grace period: {resource['resource_id']}")
                    return False

        except Exception as e:
            logger.warning(f"Failed to check grace period: {str(e)}")

    # Check for active connections/usage
    if is_resource_active(resource):
        logger.info(f"Resource still active: {resource['resource_id']}")
        # Extend TTL by 1 hour
        extend_ttl(resource, hours=1)
        return False

    return True


def is_resource_active(resource: Dict) -> bool:
    """Check if resource has active connections or recent activity"""

    resource_type = resource['resource_type']
    resource_id = resource['resource_id']

    try:
        if resource_type == 'ec2:instance':
            # Check for active connections (SSH, etc.)
            response = ec2.describe_instances(InstanceIds=[resource_id])
            if response['Reservations']:
                instance = response['Reservations'][0]['Instances'][0]

                # Check if instance has active network connections
                # (This is simplified - real implementation would check CloudWatch metrics)
                state = instance['State']['Name']
                if state == 'running':
                    # Check CloudWatch metrics for network activity
                    recent_activity = check_cloudwatch_metrics(
                        namespace='AWS/EC2',
                        metric_name='NetworkIn',
                        dimensions=[{'Name': 'InstanceId', 'Value': resource_id}],
                        minutes=15
                    )
                    return recent_activity > 1000  # More than 1KB in 15 min

        elif resource_type == 'rds:instance':
            # Check for database connections
            response = rds.describe_db_instances(DBInstanceIdentifier=resource_id)
            if response['DBInstances']:
                # Check for active connections via CloudWatch
                connections = check_cloudwatch_metrics(
                    namespace='AWS/RDS',
                    metric_name='DatabaseConnections',
                    dimensions=[{'Name': 'DBInstanceIdentifier', 'Value': resource_id}],
                    minutes=15
                )
                return connections > 0

    except Exception as e:
        logger.warning(f"Failed to check activity for {resource_id}: {str(e)}")

    return False


def check_cloudwatch_metrics(
    namespace: str,
    metric_name: str,
    dimensions: List[Dict],
    minutes: int = 15
) -> float:
    """Check CloudWatch metrics for recent activity"""

    try:
        response = cloudwatch.get_metric_statistics(
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dimensions,
            StartTime=datetime.utcnow() - timedelta(minutes=minutes),
            EndTime=datetime.utcnow(),
            Period=minutes * 60,
            Statistics=['Sum']
        )

        if response['Datapoints']:
            return response['Datapoints'][0]['Sum']

    except Exception as e:
        logger.warning(f"Failed to get CloudWatch metrics: {str(e)}")

    return 0


def delete_resource(resource: Dict) -> bool:
    """Delete a resource based on its type"""

    if DRY_RUN:
        logger.info(f"[DRY RUN] Would delete: {resource['resource_id']} ({resource['resource_type']})")
        return True

    resource_type = resource['resource_type']
    resource_id = resource['resource_id']

    try:
        if resource_type == 'ec2:instance':
            logger.info(f"Terminating EC2 instance: {resource_id}")
            ec2.terminate_instances(InstanceIds=[resource_id])
            return True

        elif resource_type == 'ec2:volume':
            logger.info(f"Deleting EBS volume: {resource_id}")
            ec2.delete_volume(VolumeId=resource_id)
            return True

        elif resource_type == 'ec2:snapshot':
            logger.info(f"Deleting snapshot: {resource_id}")
            ec2.delete_snapshot(SnapshotId=resource_id)
            return True

        elif resource_type == 'rds:instance':
            logger.info(f"Deleting RDS instance: {resource_id}")
            rds.delete_db_instance(
                DBInstanceIdentifier=resource_id,
                SkipFinalSnapshot=True,
                DeleteAutomatedBackups=True
            )
            return True

        elif resource_type == 's3:bucket':
            logger.info(f"Deleting S3 bucket: {resource_id}")
            # Empty bucket first
            bucket = boto3.resource('s3').Bucket(resource_id)
            bucket.objects.all().delete()
            bucket.delete()
            return True

        elif resource_type == 'dynamodb:table':
            logger.info(f"Deleting DynamoDB table: {resource_id}")
            dynamodb_client = boto3.client('dynamodb')
            dynamodb_client.delete_table(TableName=resource_id)
            return True

        else:
            logger.warning(f"Unknown resource type: {resource_type}")
            return False

    except Exception as e:
        logger.error(f"Failed to delete {resource_id}: {str(e)}")
        return False


def extend_ttl(resource: Dict, hours: int):
    """Extend TTL for an active resource"""

    table = dynamodb.Table(INVENTORY_TABLE_NAME)

    new_expiry = int((datetime.utcnow() + timedelta(hours=hours)).timestamp())

    try:
        table.update_item(
            Key={
                'resource_id': resource['resource_id'],
                'resource_type': resource['resource_type']
            },
            UpdateExpression='SET expiry_time = :expiry, last_extended = :now',
            ExpressionAttributeValues={
                ':expiry': new_expiry,
                ':now': int(datetime.utcnow().timestamp())
            }
        )
        logger.info(f"Extended TTL for {resource['resource_id']} by {hours} hours")

    except Exception as e:
        logger.error(f"Failed to extend TTL: {str(e)}")


def send_warning_notification(resource: Dict):
    """Send warning notification before deletion"""

    if GRACE_PERIOD_TABLE_NAME:
        # Record warning in grace period table
        grace_table = dynamodb.Table(GRACE_PERIOD_TABLE_NAME)
        grace_table.put_item(Item={
            'resource_id': resource['resource_id'],
            'warning_sent_at': int(datetime.utcnow().timestamp()),
            'expiry_time': resource['expiry_time'],
            'ttl': int((datetime.utcnow() + timedelta(hours=24)).timestamp())
        })

    message = f"""
Resource Cleanup Warning

A resource is scheduled for deletion in {GRACE_PERIOD_MINUTES} minutes:

Resource ID: {resource['resource_id']}
Resource Type: {resource['resource_type']}
Environment: {resource.get('environment', 'unknown')}
Created: {datetime.fromtimestamp(resource.get('created_at', 0)).isoformat()}
Expired: {datetime.fromtimestamp(resource['expiry_time']).isoformat()}

Tags:
{json.dumps(resource.get('tags', {}), indent=2)}

To prevent deletion:
1. Add tag "Permanent" = "true" to the resource
2. Extend the TTL via the inventory table
3. Ensure the resource is actively in use

This is an automated message from the Agent Scaffolding cleanup system.
"""

    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=f"Resource Cleanup Warning: {resource['resource_id']}",
            Message=message
        )
    except Exception as e:
        logger.error(f"Failed to send warning notification: {str(e)}")


def send_summary_notification(deleted: int, failed: int, grace_period: int):
    """Send cleanup summary notification"""

    message = f"""
Resource Cleanup Summary

Environment: {ENVIRONMENT}
Timestamp: {datetime.utcnow().isoformat()}
Dry Run: {DRY_RUN}

Results:
- Successfully deleted: {deleted}
- Failed to delete: {failed}
- In grace period: {grace_period}

Total resources processed: {deleted + failed + grace_period}
"""

    try:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject=f"Cleanup Summary - {ENVIRONMENT}",
            Message=message
        )
    except Exception as e:
        logger.error(f"Failed to send summary notification: {str(e)}")


def update_inventory(resource: Dict, status: str):
    """Update resource status in inventory"""

    table = dynamodb.Table(INVENTORY_TABLE_NAME)

    try:
        table.update_item(
            Key={
                'resource_id': resource['resource_id'],
                'resource_type': resource['resource_type']
            },
            UpdateExpression='SET cleanup_status = :status, cleanup_time = :now',
            ExpressionAttributeValues={
                ':status': status,
                ':now': int(datetime.utcnow().timestamp())
            }
        )
    except Exception as e:
        logger.error(f"Failed to update inventory: {str(e)}")


def record_metrics(deleted: int, failed: int, grace_period: int):
    """Record cleanup metrics to CloudWatch"""

    try:
        cloudwatch.put_metric_data(
            Namespace='AgentScaffolding/Cleanup',
            MetricData=[
                {
                    'MetricName': 'ResourcesDeleted',
                    'Value': deleted,
                    'Unit': 'Count',
                    'Dimensions': [
                        {'Name': 'Environment', 'Value': ENVIRONMENT}
                    ]
                },
                {
                    'MetricName': 'DeletionFailures',
                    'Value': failed,
                    'Unit': 'Count',
                    'Dimensions': [
                        {'Name': 'Environment', 'Value': ENVIRONMENT}
                    ]
                },
                {
                    'MetricName': 'GracePeriodResources',
                    'Value': grace_period,
                    'Unit': 'Count',
                    'Dimensions': [
                        {'Name': 'Environment', 'Value': ENVIRONMENT}
                    ]
                }
            ]
        )
    except Exception as e:
        logger.error(f"Failed to record metrics: {str(e)}")
