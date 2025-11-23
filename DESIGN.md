# Agent Scaffolding System - Design Document

## Executive Summary

This system provides a comprehensive framework for autonomous agent operations with infrastructure deployment capabilities. It combines Terraform-based AWS infrastructure management with long-lived, self-improving agent workflows powered by Claude Code in headless mode.

## Core Capabilities

### 1. Infrastructure as Code (Terraform + AWS)

#### 1.1 Terraform Module Architecture

**Module Organization:**
```
terraform/
├── modules/
│   ├── compute/          # EC2, ECS, Lambda resources
│   ├── networking/       # VPC, subnets, security groups
│   ├── storage/          # S3, EFS, EBS
│   ├── database/         # RDS, DynamoDB
│   ├── monitoring/       # CloudWatch, alarms
│   └── budget/           # Cost control and limits
├── environments/
│   ├── local/            # LocalStack configuration
│   ├── dev/              # Development environment
│   ├── staging/          # Staging environment
│   └── prod/             # Production (with strict guards)
└── verification/         # Test infrastructure modules
```

**Key Features:**
- **Modular Design**: Reusable, composable infrastructure components
- **Environment Separation**: Isolated state and configuration per environment
- **Budget Enforcement**: Hard limits on resource creation
- **Auto-Tagging**: All resources tagged with owner, purpose, TTL

#### 1.2 Budget Constraints & Cost Control

**Multi-Layer Protection:**

1. **Terraform Budget Module** (`modules/budget/`):
   - AWS Budget alerts with SNS notifications
   - Cost allocation tags enforcement
   - Resource count limits per service
   - Automatic cost anomaly detection

2. **Pre-Deployment Validation**:
   ```python
   # Cost estimation before apply
   terraform plan -out=plan.tfplan
   terraform show -json plan.tfplan | cost-estimator
   # Reject if estimated cost > threshold
   ```

3. **Resource Quotas**:
   - Max EC2 instances: Configurable (default: 5)
   - Max RDS instances: Configurable (default: 2)
   - Instance types: Whitelist (t3.micro, t3.small only)
   - Storage limits: Per-resource caps

4. **TTL-Based Cleanup**:
   - All resources tagged with `ttl` (time-to-live)
   - Cleanup lambda runs hourly
   - Grace period for active workloads
   - Slack/email notifications before deletion

**Implementation Example:**
```hcl
module "budget_control" {
  source = "./modules/budget"

  monthly_limit       = var.budget_limit_usd
  alert_thresholds    = [50, 80, 90, 100]
  notification_emails = var.budget_alert_emails

  resource_limits = {
    ec2_instances  = 5
    rds_instances  = 2
    ebs_volumes    = 10
    max_storage_gb = 100
  }

  allowed_instance_types = ["t3.micro", "t3.small", "t4g.micro"]

  auto_cleanup_enabled = true
  default_ttl_hours    = 24
}
```

#### 1.3 Cleanup & Resource Management

**Automated Cleanup Strategy:**

1. **Lambda-Based Cleanup Worker** (`lambda/resource-cleanup/`):
   ```python
   def cleanup_handler(event, context):
       # Find resources past TTL
       expired = find_expired_resources()

       # Grace period check (active connections, recent activity)
       safe_to_delete = check_grace_period(expired)

       # Notify before deletion (15-min warning)
       send_notifications(safe_to_delete)

       # Execute cleanup
       cleanup_resources(safe_to_delete)

       # Update state tracking
       record_cleanup_metrics()
   ```

2. **State Tracking Database** (DynamoDB):
   - Resource inventory with creation/expiry times
   - Ownership and purpose metadata
   - Cleanup history and audit logs

3. **Manual Override System**:
   - Web UI or CLI to extend TTL
   - Approval workflow for long-lived resources
   - Auto-approval for CI/CD infrastructure

#### 1.4 LocalStack Integration

**Local Development Environment:**

```yaml
# docker-compose.localstack.yml
version: '3.8'
services:
  localstack:
    image: localstack/localstack:latest
    ports:
      - "4566:4566"  # Edge service
    environment:
      - SERVICES=s3,dynamodb,lambda,ec2,ecs,ecr,rds,sns,sqs,cloudwatch
      - DEBUG=1
      - DATA_DIR=/tmp/localstack/data
      - LAMBDA_EXECUTOR=docker-reuse
      - DOCKER_HOST=unix:///var/run/docker.sock
    volumes:
      - "./localstack-data:/tmp/localstack"
      - "/var/run/docker.sock:/var/run/docker.sock"
```

**Terraform Backend Switching:**
```hcl
# backend.tf
terraform {
  backend "s3" {
    bucket         = var.environment == "local" ? "localstack-tfstate" : "prod-tfstate"
    key            = "terraform.tfstate"
    region         = "us-east-1"
    endpoint       = var.environment == "local" ? "http://localhost:4566" : null
    skip_credentials_validation = var.environment == "local"
    skip_metadata_api_check     = var.environment == "local"
    force_path_style            = var.environment == "local"
  }
}
```

### 2. End-to-End Verification System

#### 2.1 Verification Workflow Architecture

**Multi-Stage Testing Pipeline:**

```
1. Unit Tests (Terraform validate, Go/Python tests)
   ↓
2. LocalStack Integration Tests
   ↓
3. Build Phase (Docker images, artifacts)
   ↓
4. Infrastructure Deployment (Terraform apply to dev)
   ↓
5. Service Deployment (Docker containers to ECS/EC2)
   ↓
6. Health Checks & Smoke Tests
   ↓
7. Integration Tests (API endpoints, workflows)
   ↓
8. Load Tests (Optional)
   ↓
9. Cleanup (Terraform destroy)
```

#### 2.2 Verification Components

**Structure:**
```
verification/
├── terraform/           # Test infrastructure templates
│   ├── api-test/       # API service test setup
│   ├── worker-test/    # Background worker tests
│   └── database-test/  # Database integration tests
├── docker/             # Dockerfiles for services
│   └── test-harness/   # Test runner container
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
└── scripts/
    ├── verify.sh       # Main verification orchestrator
    ├── build.sh        # Docker build script
    ├── deploy.sh       # Deploy to test infra
    └── cleanup.sh      # Teardown resources
```

**Verification Orchestrator** (`verification/scripts/verify.sh`):
```bash
#!/bin/bash
set -e

ENVIRONMENT=${1:-local}
TEST_SUITE=${2:-all}

echo "🚀 Starting verification workflow for $ENVIRONMENT"

# Phase 1: Unit Tests
echo "📝 Running unit tests..."
./run-unit-tests.sh

# Phase 2: Build
echo "🔨 Building Docker images..."
./build.sh --tag verification-$(git rev-parse --short HEAD)

# Phase 3: Deploy Infrastructure
if [ "$ENVIRONMENT" = "local" ]; then
    echo "🏠 Starting LocalStack..."
    docker-compose -f docker-compose.localstack.yml up -d
    export AWS_ENDPOINT=http://localhost:4566
else
    echo "☁️  Deploying to AWS dev environment..."
fi

cd terraform/verification/$TEST_SUITE
terraform init
terraform apply -auto-approve

# Phase 4: Deploy Services
echo "🚢 Deploying services..."
export CLUSTER_NAME=$(terraform output -raw cluster_name)
export SERVICE_URL=$(terraform output -raw service_url)
./deploy-services.sh

# Phase 5: Health Checks
echo "🏥 Waiting for services to be healthy..."
timeout 300 bash -c 'until curl -f $SERVICE_URL/health; do sleep 5; done'

# Phase 6: Integration Tests
echo "🧪 Running integration tests..."
./run-integration-tests.sh --endpoint $SERVICE_URL

# Phase 7: Cleanup
echo "🧹 Cleaning up..."
terraform destroy -auto-approve

echo "✅ Verification complete!"
```

**Docker Test Harness** (`verification/docker/test-harness/Dockerfile`):
```dockerfile
FROM python:3.11-slim

# Install dependencies
RUN apt-get update && apt-get install -y \
    curl \
    jq \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python testing tools
RUN pip install pytest requests boto3 locust

# Copy test suites
COPY tests/ /tests/
COPY scripts/ /scripts/

WORKDIR /tests
ENTRYPOINT ["/scripts/run-tests.sh"]
```

#### 2.3 Test Examples

**Endpoint Testing** (`verification/tests/e2e/test_api.py`):
```python
import requests
import pytest
import os

BASE_URL = os.getenv('SERVICE_URL')

class TestAPIEndpoints:
    def test_health_check(self):
        """Verify service is healthy"""
        response = requests.get(f"{BASE_URL}/health")
        assert response.status_code == 200
        assert response.json()['status'] == 'healthy'

    def test_create_resource(self):
        """Test resource creation workflow"""
        # Create
        create_response = requests.post(
            f"{BASE_URL}/api/resources",
            json={"name": "test-resource", "type": "verification"}
        )
        assert create_response.status_code == 201
        resource_id = create_response.json()['id']

        # Retrieve
        get_response = requests.get(f"{BASE_URL}/api/resources/{resource_id}")
        assert get_response.status_code == 200
        assert get_response.json()['name'] == "test-resource"

        # Delete
        delete_response = requests.delete(f"{BASE_URL}/api/resources/{resource_id}")
        assert delete_response.status_code == 204

    def test_database_integration(self):
        """Verify database connectivity and operations"""
        # This would test actual database operations
        pass
```

### 3. Long-Lived Agent Workflows

#### 3.1 Agent Architecture Overview

**System Components:**

```
┌─────────────────────────────────────────────────────────┐
│                   Orchestrator Node                      │
│  (Main Claude Code instance in headless mode)           │
│  - Task planning & decomposition                        │
│  - Worker node management                               │
│  - State coordination                                   │
│  - Self-improvement loops                               │
└────────────┬────────────────────────────────────────────┘
             │
             ├─── Dispatches to ───┐
             │                      │
┌────────────▼───────┐  ┌──────────▼─────────┐  ┌────────▼──────────┐
│  Worker Node 1     │  │  Worker Node 2     │  │  Worker Node N    │
│  (Claude Code)     │  │  (Claude Code)     │  │  (Claude Code)    │
│                    │  │                    │  │                   │
│  - Terraform ops   │  │  - Testing/verify  │  │  - Code analysis  │
│  - Infrastructure  │  │  - CI/CD           │  │  - Documentation  │
└────────────────────┘  └────────────────────┘  └───────────────────┘
             │                      │                      │
             └──────────┬───────────┴──────────────────────┘
                        │
             ┌──────────▼──────────┐
             │  Shared State Store │
             │  - Agent memory     │
             │  - Context database │
             │  - Grading results  │
             │  - Knowledge base   │
             └─────────────────────┘
```

#### 3.2 Claude Code Headless Mode Integration

**Orchestrator Implementation** (`agent/orchestrator/main.py`):

```python
import asyncio
import subprocess
import json
from typing import List, Dict, Optional
from dataclasses import dataclass
from enum import Enum

class TaskStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class AgentTask:
    id: str
    type: str  # terraform, verify, analyze, document
    description: str
    context: Dict
    priority: int
    dependencies: List[str]
    status: TaskStatus
    assigned_worker: Optional[str] = None
    result: Optional[Dict] = None
    attempts: int = 0

class ClaudeCodeWorker:
    """Manages a Claude Code instance in headless mode"""

    def __init__(self, worker_id: str, workspace_dir: str):
        self.worker_id = worker_id
        self.workspace_dir = workspace_dir
        self.process: Optional[subprocess.Popen] = None
        self.is_busy = False

    async def start(self):
        """Start Claude Code in headless mode"""
        cmd = [
            "claude-code",
            "--headless",
            "--workspace", self.workspace_dir,
            "--session-id", self.worker_id,
            "--output-format", "json"
        ]

        self.process = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        # Wait for initialization
        await self._wait_for_ready()

    async def execute_task(self, task: AgentTask) -> Dict:
        """Execute a task using Claude Code"""
        self.is_busy = True

        try:
            # Build prompt from task
            prompt = self._build_prompt(task)

            # Send to Claude Code stdin
            self.process.stdin.write(json.dumps({
                "task_id": task.id,
                "prompt": prompt,
                "context": task.context
            }) + "\n")
            self.process.stdin.flush()

            # Read response
            result = await self._read_response()

            return result

        finally:
            self.is_busy = False

    def _build_prompt(self, task: AgentTask) -> str:
        """Build a detailed prompt for Claude Code"""

        prompts = {
            "terraform": f"""
                Deploy infrastructure for: {task.description}

                Context: {json.dumps(task.context, indent=2)}

                Steps:
                1. Review existing Terraform modules
                2. Create/modify Terraform configuration
                3. Validate with terraform plan
                4. Apply with budget checks
                5. Output resource details

                Budget limit: ${task.context.get('budget_limit', 50)}
                Environment: {task.context.get('environment', 'dev')}
            """,

            "verify": f"""
                Run verification workflow for: {task.description}

                Context: {json.dumps(task.context, indent=2)}

                Steps:
                1. Build Docker images
                2. Deploy to test infrastructure
                3. Run integration tests
                4. Collect test results
                5. Cleanup resources
                6. Report results

                Service: {task.context.get('service_name')}
                Test suite: {task.context.get('test_suite', 'all')}
            """,

            "analyze": f"""
                Analyze codebase: {task.description}

                Context: {json.dumps(task.context, indent=2)}

                Provide:
                1. Architecture overview
                2. Potential issues
                3. Optimization opportunities
                4. Security concerns
                5. Recommendations
            """
        }

        return prompts.get(task.type, task.description)

    async def _read_response(self) -> Dict:
        """Read JSON response from Claude Code"""
        # Implementation would read from stdout
        # and parse JSON response
        pass

    async def _wait_for_ready(self):
        """Wait for worker to be ready"""
        # Poll for ready status
        pass

    async def shutdown(self):
        """Gracefully shutdown the worker"""
        if self.process:
            self.process.terminate()
            self.process.wait(timeout=30)

class AgentOrchestrator:
    """Main orchestrator for managing multiple Claude Code workers"""

    def __init__(self, num_workers: int = 3):
        self.num_workers = num_workers
        self.workers: List[ClaudeCodeWorker] = []
        self.task_queue: List[AgentTask] = []
        self.memory = AgentMemory()
        self.grader = SelfGrader()

    async def initialize(self):
        """Initialize worker pool"""
        for i in range(self.num_workers):
            worker = ClaudeCodeWorker(
                worker_id=f"worker-{i}",
                workspace_dir=f"/tmp/agent-workspace-{i}"
            )
            await worker.start()
            self.workers.append(worker)

    async def submit_task(self, task: AgentTask):
        """Submit a task to the orchestrator"""
        self.task_queue.append(task)
        await self._schedule_tasks()

    async def _schedule_tasks(self):
        """Schedule tasks to available workers"""
        while self.task_queue:
            # Find available worker
            worker = self._get_available_worker()
            if not worker:
                break

            # Get next task (considering dependencies and priority)
            task = self._get_next_task()
            if not task:
                break

            # Assign and execute
            task.assigned_worker = worker.worker_id
            task.status = TaskStatus.IN_PROGRESS

            # Execute asynchronously
            asyncio.create_task(self._execute_task(worker, task))

    def _get_available_worker(self) -> Optional[ClaudeCodeWorker]:
        """Find an available worker"""
        for worker in self.workers:
            if not worker.is_busy:
                return worker
        return None

    def _get_next_task(self) -> Optional[AgentTask]:
        """Get next task from queue (priority + dependencies)"""
        for task in sorted(self.task_queue, key=lambda t: t.priority, reverse=True):
            if task.status == TaskStatus.PENDING:
                # Check dependencies
                deps_complete = all(
                    self._is_task_complete(dep_id)
                    for dep_id in task.dependencies
                )
                if deps_complete:
                    self.task_queue.remove(task)
                    return task
        return None

    def _is_task_complete(self, task_id: str) -> bool:
        """Check if a task is complete"""
        # Implementation would check task status
        pass

    async def _execute_task(self, worker: ClaudeCodeWorker, task: AgentTask):
        """Execute a task and handle result"""
        try:
            # Add context from memory
            task.context['memory'] = await self.memory.get_relevant_context(task)

            # Execute
            result = await worker.execute_task(task)

            # Update task
            task.status = TaskStatus.COMPLETED
            task.result = result

            # Store in memory
            await self.memory.store_task_result(task)

            # Grade the result
            grade = await self.grader.grade_task_result(task)
            await self.memory.store_grade(task.id, grade)

            # Learn from result
            if grade['score'] < 0.7:  # Below threshold
                await self._improve_from_failure(task, grade)

            # Schedule dependent tasks
            await self._schedule_tasks()

        except Exception as e:
            task.status = TaskStatus.FAILED
            task.attempts += 1

            # Retry logic
            if task.attempts < 3:
                task.status = TaskStatus.PENDING
                self.task_queue.append(task)
                await self._schedule_tasks()

    async def _improve_from_failure(self, task: AgentTask, grade: Dict):
        """Learn from failed tasks and improve"""
        # Analyze what went wrong
        issues = grade.get('issues', [])

        # Store lessons learned
        await self.memory.store_lesson({
            'task_type': task.type,
            'issues': issues,
            'context': task.context,
            'recommendations': grade.get('recommendations', [])
        })

        # Update prompts/strategies
        # This could involve modifying the prompt templates
        # or adjusting task decomposition strategies

    async def shutdown(self):
        """Shutdown all workers"""
        for worker in self.workers:
            await worker.shutdown()

```

#### 3.3 Agent Communication Protocol

**Message Format** (JSON over stdin/stdout):

```json
{
  "message_id": "msg-123",
  "message_type": "task_request",
  "timestamp": "2025-11-23T10:00:00Z",
  "sender": "orchestrator",
  "recipient": "worker-1",
  "payload": {
    "task_id": "task-456",
    "task_type": "terraform",
    "description": "Deploy API service to dev",
    "context": {
      "service_name": "api-service",
      "environment": "dev",
      "budget_limit": 25,
      "memory": {
        "similar_tasks": [...],
        "lessons_learned": [...]
      }
    },
    "timeout": 3600
  }
}
```

**Response Format:**

```json
{
  "message_id": "msg-124",
  "in_reply_to": "msg-123",
  "message_type": "task_response",
  "timestamp": "2025-11-23T10:15:00Z",
  "sender": "worker-1",
  "status": "completed",
  "payload": {
    "task_id": "task-456",
    "result": {
      "success": true,
      "resources_created": [
        "aws_instance.api-server",
        "aws_security_group.api-sg"
      ],
      "outputs": {
        "api_url": "http://...",
        "instance_id": "i-..."
      },
      "cost_estimate": 15.50,
      "execution_time": 900
    },
    "logs": "...",
    "artifacts": ["terraform.tfstate", "plan.json"]
  }
}
```

### 4. Memory & Context Storage System

#### 4.1 Memory Architecture

**Storage Layers:**

```
┌──────────────────────────────────────────────────────┐
│              Application Layer                       │
│  (Orchestrator, Workers, Grader)                    │
└────────────┬─────────────────────────────────────────┘
             │
┌────────────▼─────────────────────────────────────────┐
│           Memory Manager                             │
│  - Query interface                                   │
│  - Context retrieval                                 │
│  - Embeddings generation                             │
└────────────┬─────────────────────────────────────────┘
             │
      ┌──────┴──────┬──────────────┬─────────────┐
      │             │              │             │
┌─────▼──────┐ ┌───▼────────┐ ┌──▼──────┐ ┌────▼────────┐
│  Vector DB │ │ Time-series│ │ Graph   │ │   Object    │
│  (ChromaDB)│ │   (InfluxDB│ │  (Neo4j)│ │Storage (S3) │
│            │ │    /Timescale│ │         │ │             │
│ Embeddings │ │  Metrics   │ │Relationships│  Artifacts │
└────────────┘ └────────────┘ └─────────┘ └─────────────┘
```

#### 4.2 Memory Manager Implementation

**Structure** (`agent/memory/`):

```python
from typing import List, Dict, Optional
import chromadb
from chromadb.config import Settings
import json
from datetime import datetime
import numpy as np

class AgentMemory:
    """Persistent memory system for agent operations"""

    def __init__(self, storage_path: str = "./agent-memory"):
        # Vector database for semantic search
        self.chroma_client = chromadb.Client(Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=storage_path
        ))

        # Collections for different memory types
        self.task_memory = self.chroma_client.get_or_create_collection("tasks")
        self.lesson_memory = self.chroma_client.get_or_create_collection("lessons")
        self.context_memory = self.chroma_client.get_or_create_collection("contexts")

        # Time-series database connection (for metrics)
        # self.timeseries = InfluxDBClient(...)

        # Graph database (for relationships)
        # self.graph = Neo4jClient(...)

    async def store_task_result(self, task: AgentTask):
        """Store task execution result"""

        # Create embedding-friendly representation
        doc = self._task_to_document(task)

        # Store in vector DB
        self.task_memory.add(
            documents=[doc],
            metadatas=[{
                "task_id": task.id,
                "type": task.type,
                "status": task.status.value,
                "timestamp": datetime.utcnow().isoformat(),
                "success": task.status == TaskStatus.COMPLETED,
                "worker": task.assigned_worker
            }],
            ids=[task.id]
        )

        # Store metrics
        # await self._store_metrics(task)

        # Update knowledge graph
        # await self._update_graph(task)

    async def get_relevant_context(
        self,
        task: AgentTask,
        top_k: int = 5
    ) -> Dict:
        """Retrieve relevant context for a task"""

        # Query for similar tasks
        query = self._task_to_document(task)
        results = self.task_memory.query(
            query_texts=[query],
            n_results=top_k,
            where={"type": task.type}
        )

        # Get relevant lessons
        lessons = self._get_relevant_lessons(task)

        return {
            "similar_tasks": results,
            "lessons_learned": lessons,
            "historical_success_rate": self._calculate_success_rate(task.type),
            "common_pitfalls": self._get_common_pitfalls(task.type)
        }

    async def store_lesson(self, lesson: Dict):
        """Store a learned lesson"""

        doc = f"""
        Task type: {lesson['task_type']}
        Issues encountered: {', '.join(lesson['issues'])}
        Recommendations: {', '.join(lesson['recommendations'])}
        """

        lesson_id = f"lesson-{datetime.utcnow().timestamp()}"

        self.lesson_memory.add(
            documents=[doc],
            metadatas=[{
                "task_type": lesson['task_type'],
                "timestamp": datetime.utcnow().isoformat(),
                "issue_count": len(lesson['issues'])
            }],
            ids=[lesson_id]
        )

    def _get_relevant_lessons(self, task: AgentTask) -> List[Dict]:
        """Get lessons learned for similar tasks"""

        results = self.lesson_memory.query(
            query_texts=[task.description],
            n_results=3,
            where={"task_type": task.type}
        )

        return results['documents'] if results else []

    def _task_to_document(self, task: AgentTask) -> str:
        """Convert task to searchable document"""

        return f"""
        Task: {task.description}
        Type: {task.type}
        Context: {json.dumps(task.context)}
        Result: {json.dumps(task.result) if task.result else 'N/A'}
        """

    def _calculate_success_rate(self, task_type: str) -> float:
        """Calculate historical success rate for task type"""

        # Query all tasks of this type
        # Count successes vs failures
        # Return ratio
        pass

    def _get_common_pitfalls(self, task_type: str) -> List[str]:
        """Get common failure patterns for task type"""

        # Query failed tasks
        # Extract common issues
        # Return list
        pass

    async def store_grade(self, task_id: str, grade: Dict):
        """Store grading result"""

        # Store in metadata or separate collection
        pass

    async def export_knowledge_base(self, output_path: str):
        """Export all learned knowledge to file"""

        knowledge = {
            "tasks": self.task_memory.get(),
            "lessons": self.lesson_memory.get(),
            "export_time": datetime.utcnow().isoformat()
        }

        with open(output_path, 'w') as f:
            json.dump(knowledge, f, indent=2)

    async def import_knowledge_base(self, input_path: str):
        """Import knowledge from file"""

        with open(input_path, 'r') as f:
            knowledge = json.load(f)

        # Import tasks
        # Import lessons
        # Update collections
```

#### 4.3 Context Schema

**Task Context:**
```json
{
  "task_id": "task-123",
  "type": "terraform",
  "created_at": "2025-11-23T10:00:00Z",
  "completed_at": "2025-11-23T10:15:00Z",
  "input": {
    "description": "Deploy API service",
    "parameters": {...}
  },
  "output": {
    "status": "success",
    "result": {...}
  },
  "context": {
    "environment": "dev",
    "budget_used": 15.50
  },
  "performance": {
    "execution_time": 900,
    "retries": 0,
    "errors": []
  }
}
```

**Lesson Schema:**
```json
{
  "lesson_id": "lesson-456",
  "learned_at": "2025-11-23T10:20:00Z",
  "trigger_task": "task-123",
  "category": "terraform_error",
  "issue": "Exceeded budget limit",
  "root_cause": "Did not check plan cost before apply",
  "solution": "Always run cost estimate before terraform apply",
  "applicability": ["terraform"],
  "confidence": 0.95
}
```

### 5. Self-Improvement & Grading System

#### 5.1 Grading Framework

**Multi-Dimensional Grading:**

```python
from typing import Dict, List
from dataclasses import dataclass
import json

@dataclass
class GradingCriteria:
    """Criteria for grading task execution"""
    name: str
    weight: float
    evaluator: callable

class SelfGrader:
    """Grades agent performance and identifies improvements"""

    def __init__(self):
        self.criteria = self._initialize_criteria()

    def _initialize_criteria(self) -> Dict[str, GradingCriteria]:
        """Define grading criteria by task type"""

        return {
            "terraform": [
                GradingCriteria("success", 0.3, self._grade_success),
                GradingCriteria("efficiency", 0.2, self._grade_efficiency),
                GradingCriteria("cost", 0.2, self._grade_cost),
                GradingCriteria("best_practices", 0.15, self._grade_best_practices),
                GradingCriteria("security", 0.15, self._grade_security)
            ],
            "verify": [
                GradingCriteria("success", 0.3, self._grade_success),
                GradingCriteria("coverage", 0.25, self._grade_test_coverage),
                GradingCriteria("efficiency", 0.2, self._grade_efficiency),
                GradingCriteria("cleanup", 0.15, self._grade_cleanup),
                GradingCriteria("accuracy", 0.1, self._grade_accuracy)
            ]
        }

    async def grade_task_result(self, task: AgentTask) -> Dict:
        """Grade a completed task"""

        criteria = self.criteria.get(task.type, [])
        scores = {}
        issues = []
        recommendations = []

        for criterion in criteria:
            score, detail = await criterion.evaluator(task)
            scores[criterion.name] = {
                "score": score,
                "weight": criterion.weight,
                "detail": detail
            }

            if score < 0.7:  # Below threshold
                issues.append(f"{criterion.name}: {detail['issue']}")
                recommendations.append(detail.get('recommendation', ''))

        # Calculate weighted score
        total_score = sum(
            s['score'] * s['weight']
            for s in scores.values()
        )

        return {
            "task_id": task.id,
            "overall_score": total_score,
            "scores": scores,
            "issues": issues,
            "recommendations": list(filter(None, recommendations)),
            "passed": total_score >= 0.7
        }

    async def _grade_success(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade based on task success"""

        if task.status == TaskStatus.COMPLETED and task.result.get('success'):
            return 1.0, {"issue": None}
        elif task.status == TaskStatus.FAILED:
            return 0.0, {
                "issue": "Task failed to complete",
                "recommendation": "Review error logs and retry with adjustments"
            }
        else:
            return 0.5, {"issue": "Task incomplete"}

    async def _grade_efficiency(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade based on execution efficiency"""

        if not task.result:
            return 0.0, {"issue": "No result to evaluate"}

        execution_time = task.result.get('execution_time', 0)

        # Define expected times by task type
        expected_times = {
            "terraform": 600,  # 10 minutes
            "verify": 1800,    # 30 minutes
            "analyze": 300     # 5 minutes
        }

        expected = expected_times.get(task.type, 600)

        if execution_time <= expected:
            score = 1.0
            detail = {"issue": None}
        elif execution_time <= expected * 1.5:
            score = 0.7
            detail = {
                "issue": f"Took {execution_time}s (expected ~{expected}s)",
                "recommendation": "Optimize workflow to reduce execution time"
            }
        else:
            score = 0.4
            detail = {
                "issue": f"Significantly slower: {execution_time}s vs {expected}s expected",
                "recommendation": "Review for bottlenecks and optimize critical path"
            }

        return score, detail

    async def _grade_cost(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade based on cost efficiency"""

        if task.type != "terraform":
            return 1.0, {"issue": None}

        actual_cost = task.result.get('cost_estimate', 0)
        budget = task.context.get('budget_limit', 50)

        if actual_cost <= budget * 0.8:
            score = 1.0
            detail = {"issue": None}
        elif actual_cost <= budget:
            score = 0.8
            detail = {
                "issue": f"Near budget limit (${actual_cost} / ${budget})",
                "recommendation": "Consider optimizing resource selection"
            }
        else:
            score = 0.0
            detail = {
                "issue": f"Exceeded budget (${actual_cost} > ${budget})",
                "recommendation": "Must reduce resource costs or increase budget"
            }

        return score, detail

    async def _grade_best_practices(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade adherence to best practices"""

        # Check for:
        # - Proper tagging
        # - Module usage
        # - State management
        # - Documentation

        issues = []

        if task.type == "terraform":
            result = task.result or {}
            resources = result.get('resources_created', [])

            # Check tagging
            if not all('tags' in r for r in resources):
                issues.append("Resources missing required tags")

            # Check module usage
            if len(resources) > 5 and not any('module.' in r for r in resources):
                issues.append("Should use modules for complex deployments")

        if not issues:
            return 1.0, {"issue": None}
        else:
            return 0.6, {
                "issue": "; ".join(issues),
                "recommendation": "Review best practices documentation"
            }

    async def _grade_security(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade security posture"""

        # Check for:
        # - Open security groups
        # - Unencrypted storage
        # - Public access
        # - IAM permissions

        security_issues = []

        if task.type == "terraform":
            # This would analyze the terraform plan/state
            # for security anti-patterns
            pass

        if not security_issues:
            return 1.0, {"issue": None}
        else:
            return 0.3, {
                "issue": "; ".join(security_issues),
                "recommendation": "Fix security issues immediately"
            }

    async def _grade_test_coverage(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade test coverage"""

        if task.type != "verify":
            return 1.0, {"issue": None}

        coverage = task.result.get('coverage_percent', 0)

        if coverage >= 80:
            return 1.0, {"issue": None}
        elif coverage >= 60:
            return 0.7, {
                "issue": f"Coverage at {coverage}% (target: 80%)",
                "recommendation": "Add tests for uncovered code paths"
            }
        else:
            return 0.4, {
                "issue": f"Low coverage: {coverage}%",
                "recommendation": "Significantly expand test suite"
            }

    async def _grade_cleanup(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade resource cleanup"""

        cleanup_complete = task.result.get('cleanup_complete', False)

        if cleanup_complete:
            return 1.0, {"issue": None}
        else:
            return 0.0, {
                "issue": "Resources not cleaned up",
                "recommendation": "Ensure all test resources are destroyed"
            }

    async def _grade_accuracy(self, task: AgentTask) -> tuple[float, Dict]:
        """Grade test accuracy"""

        false_positives = task.result.get('false_positives', 0)
        false_negatives = task.result.get('false_negatives', 0)

        if false_positives == 0 and false_negatives == 0:
            return 1.0, {"issue": None}
        else:
            return 0.6, {
                "issue": f"FP: {false_positives}, FN: {false_negatives}",
                "recommendation": "Review and improve test assertions"
            }
```

#### 5.2 Self-Improvement Loop

**Improvement Cycle:**

```
1. Execute Task
   ↓
2. Grade Result
   ↓
3. Identify Issues
   ↓
4. Extract Lessons
   ↓
5. Update Strategies
   ↓
6. Store Knowledge
   ↓
7. Apply to Future Tasks ──┐
   ↑                        │
   └────────────────────────┘
```

**Implementation** (`agent/improvement/improver.py`):

```python
class SelfImprover:
    """Implements self-improvement mechanisms"""

    def __init__(self, memory: AgentMemory, grader: SelfGrader):
        self.memory = memory
        self.grader = grader
        self.strategies = self._load_strategies()

    async def analyze_performance(self, time_window: str = "24h") -> Dict:
        """Analyze recent performance trends"""

        # Get recent tasks
        recent_tasks = await self.memory.query_tasks(time_window)

        # Calculate metrics
        success_rate = self._calculate_success_rate(recent_tasks)
        avg_score = self._calculate_avg_score(recent_tasks)
        common_failures = self._identify_common_failures(recent_tasks)

        return {
            "success_rate": success_rate,
            "average_score": avg_score,
            "common_failures": common_failures,
            "trend": self._calculate_trend(recent_tasks)
        }

    async def generate_improvements(self, analysis: Dict) -> List[Dict]:
        """Generate improvement recommendations"""

        improvements = []

        # If success rate is low
        if analysis['success_rate'] < 0.7:
            improvements.append({
                "type": "strategy_adjustment",
                "action": "increase_validation",
                "reason": "Low success rate detected"
            })

        # If common failures exist
        for failure_pattern in analysis['common_failures']:
            improvements.append({
                "type": "prompt_enhancement",
                "action": "add_preventive_check",
                "target": failure_pattern,
                "reason": "Recurring failure pattern"
            })

        return improvements

    async def apply_improvements(self, improvements: List[Dict]):
        """Apply improvement recommendations"""

        for improvement in improvements:
            if improvement['type'] == 'prompt_enhancement':
                await self._enhance_prompt(improvement)
            elif improvement['type'] == 'strategy_adjustment':
                await self._adjust_strategy(improvement)

    async def _enhance_prompt(self, improvement: Dict):
        """Enhance prompt templates based on learnings"""

        # Load current prompt template
        # Add preventive checks or guidance
        # Save updated template
        pass

    async def _adjust_strategy(self, improvement: Dict):
        """Adjust task execution strategies"""

        # Modify task decomposition
        # Adjust validation steps
        # Update retry logic
        pass

    def _calculate_success_rate(self, tasks: List[AgentTask]) -> float:
        """Calculate success rate from tasks"""
        if not tasks:
            return 0.0
        successful = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
        return successful / len(tasks)

    def _calculate_avg_score(self, tasks: List[AgentTask]) -> float:
        """Calculate average grade score"""
        # Get grades for tasks
        # Calculate average
        pass

    def _identify_common_failures(self, tasks: List[AgentTask]) -> List[str]:
        """Identify common failure patterns"""
        # Analyze failed tasks
        # Extract common issues
        # Return patterns
        pass

    def _calculate_trend(self, tasks: List[AgentTask]) -> str:
        """Calculate performance trend"""
        # Compare recent vs older performance
        # Return "improving", "stable", or "declining"
        pass
```

#### 5.3 Iterative Prompt Optimization

**Prompt Evolution System:**

```python
class PromptOptimizer:
    """Optimizes prompts based on performance feedback"""

    def __init__(self, memory: AgentMemory):
        self.memory = memory
        self.prompt_versions = {}

    async def optimize_prompt(
        self,
        task_type: str,
        current_prompt: str,
        performance_data: Dict
    ) -> str:
        """Generate optimized prompt based on performance"""

        # Analyze what went wrong
        common_issues = performance_data.get('common_failures', [])

        # Generate enhancements
        enhancements = []

        for issue in common_issues:
            if "budget" in issue.lower():
                enhancements.append(
                    "CRITICAL: Always check cost estimates before applying. "
                    "Reject if over budget."
                )
            elif "security" in issue.lower():
                enhancements.append(
                    "SECURITY: Review all security groups, IAM policies, and "
                    "encryption settings before deployment."
                )
            elif "cleanup" in issue.lower():
                enhancements.append(
                    "CLEANUP: Ensure all resources are properly tagged with TTL "
                    "and cleanup procedures are in place."
                )

        # Build enhanced prompt
        enhanced_prompt = current_prompt
        if enhancements:
            enhanced_prompt += "\n\n**Important Reminders:**\n"
            enhanced_prompt += "\n".join(f"- {e}" for e in enhancements)

        # Version and store
        version = self._create_version(task_type, enhanced_prompt)

        return enhanced_prompt

    def _create_version(self, task_type: str, prompt: str) -> str:
        """Create versioned prompt"""
        # Store prompt with version number
        # Track performance by version
        pass
```

### 6. Implementation Roadmap

#### Phase 1: Foundation (Week 1-2)

1. **Repository Structure**
   - Create directory layout
   - Initialize Terraform modules
   - Set up Python project structure
   - Configure LocalStack

2. **Core Terraform Modules**
   - Budget module with cost tracking
   - Cleanup lambda with TTL enforcement
   - Basic compute/networking modules
   - LocalStack backend configuration

3. **Basic Agent Framework**
   - Claude Code worker wrapper
   - Simple task queue
   - Basic orchestrator

#### Phase 2: Integration & Verification (Week 3-4)

1. **Verification System**
   - Docker build pipeline
   - LocalStack integration tests
   - AWS deployment workflow
   - Cleanup automation

2. **Memory System**
   - ChromaDB integration
   - Task result storage
   - Context retrieval

3. **Testing**
   - Unit tests for modules
   - Integration tests with LocalStack
   - E2E verification workflow

#### Phase 3: Advanced Features (Week 5-6)

1. **Multi-Agent Orchestration**
   - Worker pool management
   - Task dependencies
   - Load balancing

2. **Grading System**
   - Multi-criteria grading
   - Performance tracking
   - Issue identification

3. **Self-Improvement**
   - Lesson storage and retrieval
   - Prompt optimization
   - Strategy adjustment

#### Phase 4: Polish & Optimization (Week 7-8)

1. **Monitoring & Observability**
   - Metrics collection
   - Logging aggregation
   - Dashboards

2. **Documentation**
   - User guide
   - API documentation
   - Examples and tutorials

3. **Production Readiness**
   - Security hardening
   - Performance optimization
   - Backup and recovery

## Technology Stack

### Infrastructure
- **Terraform**: Infrastructure as Code
- **AWS**: Cloud provider (EC2, ECS, Lambda, S3, DynamoDB, RDS)
- **LocalStack**: Local AWS simulation
- **Docker**: Containerization

### Agent Framework
- **Python 3.11+**: Primary language
- **Claude Code**: Agent execution (headless mode)
- **asyncio**: Asynchronous orchestration

### Storage & Memory
- **ChromaDB**: Vector database for semantic search
- **PostgreSQL/DynamoDB**: Relational/NoSQL storage
- **S3**: Object storage for artifacts

### Verification & Testing
- **pytest**: Python testing
- **Terratest**: Terraform testing
- **Docker Compose**: Multi-container testing
- **requests/httpx**: HTTP testing

### Monitoring
- **CloudWatch**: AWS metrics
- **Prometheus**: Metrics collection
- **Grafana**: Visualization

## Security Considerations

1. **Credentials Management**
   - AWS credentials via environment variables or IAM roles
   - No hardcoded secrets
   - Secrets Manager for sensitive data

2. **Budget Protection**
   - Multiple layers of cost control
   - Automatic resource termination
   - Billing alerts

3. **Network Security**
   - Minimal security group rules
   - Private subnets for databases
   - VPC isolation

4. **Access Control**
   - Principle of least privilege
   - IAM policies for each component
   - MFA for production access

## Scalability Considerations

1. **Worker Scaling**
   - Dynamic worker pool sizing
   - Auto-scaling based on queue depth
   - Resource limits per worker

2. **State Management**
   - Distributed state storage
   - Locking mechanisms
   - State backup and recovery

3. **Cost Optimization**
   - Spot instances for workers
   - Auto-shutdown of idle resources
   - Resource right-sizing

## Next Steps

1. Review and approve design
2. Set up development environment
3. Begin Phase 1 implementation
4. Iterate based on feedback

---

**Document Version**: 1.0
**Last Updated**: 2025-11-23
**Author**: Claude (Agent Scaffolding System)
