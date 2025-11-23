# Agent Scaffolding System

A comprehensive framework for autonomous agent operations with infrastructure deployment capabilities, combining Terraform-based AWS infrastructure management with long-lived, self-improving agent workflows powered by Claude Code.

## Features

### 🏗️ Infrastructure as Code
- **Terraform modules** for AWS resource management
- **Budget constraints** and automatic cost control
- **TTL-based cleanup** to prevent runaway costs
- **LocalStack support** for local development

### 🤖 Long-Lived Agent Workflows
- **Claude Code orchestration** in headless mode
- **Multi-agent dispatching** for parallel execution
- **Memory system** with semantic search
- **Self-improvement** through grading and learning

### ✅ End-to-End Verification
- **Docker-based testing** with full infrastructure spin-up
- **Integration tests** with real AWS services
- **Endpoint testing** and health checks
- **Automatic cleanup** after verification

## Quick Start

### Prerequisites

- Python 3.11+
- Terraform 1.5+
- Docker and Docker Compose
- AWS CLI configured (or LocalStack for local dev)
- Claude Code installed

### Local Development with LocalStack

```bash
# Start LocalStack
docker-compose -f docker-compose.localstack.yml up -d

# Initialize Terraform with LocalStack
cd terraform/environments/local
terraform init
terraform plan
terraform apply

# Run verification workflow
cd verification/scripts
./verify.sh local
```

### AWS Deployment

```bash
# Set up AWS credentials
export AWS_PROFILE=your-profile

# Deploy to dev environment
cd terraform/environments/dev
terraform init
terraform plan
terraform apply

# Run verification against AWS
cd verification/scripts
./verify.sh dev
```

### Agent Orchestration

```bash
# Start the agent orchestrator
cd agent
python -m orchestrator.main --workers 3

# Submit a task
python -m orchestrator.client submit \
  --type terraform \
  --description "Deploy API service" \
  --environment dev \
  --budget 25
```

## Project Structure

```
.
├── terraform/              # Infrastructure as Code
│   ├── modules/           # Reusable Terraform modules
│   │   ├── budget/        # Cost control and budgets
│   │   ├── cleanup/       # TTL-based resource cleanup
│   │   ├── compute/       # EC2, ECS, Lambda
│   │   ├── networking/    # VPC, subnets, security groups
│   │   ├── storage/       # S3, EFS, EBS
│   │   ├── database/      # RDS, DynamoDB
│   │   └── monitoring/    # CloudWatch, alarms
│   ├── environments/      # Environment configs
│   │   ├── local/         # LocalStack
│   │   ├── dev/           # Development
│   │   ├── staging/       # Staging
│   │   └── prod/          # Production
│   └── verification/      # Test infrastructure
│
├── agent/                 # Agent orchestration system
│   ├── orchestrator/      # Main orchestrator
│   ├── workers/           # Worker node management
│   ├── memory/            # Context and memory storage
│   ├── grading/           # Self-grading system
│   └── improvement/       # Self-improvement loops
│
├── verification/          # Testing and verification
│   ├── terraform/         # Test infrastructure
│   ├── docker/            # Container definitions
│   ├── tests/             # Test suites
│   │   ├── unit/
│   │   ├── integration/
│   │   └── e2e/
│   └── scripts/           # Verification workflows
│
├── docs/                  # Documentation
├── scripts/               # Utility scripts
└── DESIGN.md             # Detailed design document
```

## Key Concepts

### Budget Control

All deployments are protected by multiple layers of cost control:

1. **Terraform budget module** - Hard limits on spending
2. **Pre-deployment validation** - Cost estimation before apply
3. **Resource quotas** - Limits on instance counts and types
4. **TTL-based cleanup** - Automatic resource termination

### Agent Memory

The agent system maintains persistent memory across tasks:

- **Vector database** (ChromaDB) for semantic search
- **Task history** with results and performance metrics
- **Lessons learned** from failures and successes
- **Context retrieval** for similar tasks

### Self-Improvement

Agents continuously improve through:

1. **Multi-dimensional grading** of task execution
2. **Issue identification** and root cause analysis
3. **Lesson extraction** and storage
4. **Prompt optimization** based on performance
5. **Strategy adjustment** for future tasks

## Configuration

### Environment Variables

```bash
# AWS Configuration
export AWS_REGION=us-east-1
export AWS_PROFILE=your-profile

# Budget Limits
export BUDGET_LIMIT_USD=100
export BUDGET_ALERT_EMAILS=alerts@example.com

# Agent Configuration
export AGENT_WORKERS=3
export AGENT_WORKSPACE=/tmp/agent-workspace
export AGENT_MEMORY_PATH=./agent-memory

# LocalStack (for local dev)
export AWS_ENDPOINT=http://localhost:4566
```

### Terraform Variables

Create `terraform.tfvars` in your environment directory:

```hcl
# Budget Configuration
budget_limit_usd = 50
budget_alert_emails = ["team@example.com"]

# Resource Limits
resource_limits = {
  ec2_instances  = 5
  rds_instances  = 2
  ebs_volumes    = 10
  max_storage_gb = 100
}

# Allowed Instance Types
allowed_instance_types = ["t3.micro", "t3.small", "t4g.micro"]

# Cleanup Configuration
auto_cleanup_enabled = true
default_ttl_hours    = 24
```

## Usage Examples

### Example 1: Deploy a Web Service

```python
from agent.orchestrator import AgentOrchestrator, AgentTask

orchestrator = AgentOrchestrator(num_workers=2)
await orchestrator.initialize()

task = AgentTask(
    id="deploy-web-service",
    type="terraform",
    description="Deploy web service with database",
    context={
        "service_name": "web-api",
        "environment": "dev",
        "budget_limit": 30,
        "requires_database": True
    },
    priority=1,
    dependencies=[]
)

await orchestrator.submit_task(task)
```

### Example 2: Run Verification Workflow

```bash
# Build Docker image
cd verification/docker
docker build -t my-service:latest .

# Run full verification
cd verification/scripts
./verify.sh dev my-service:latest

# This will:
# 1. Deploy test infrastructure
# 2. Launch the service
# 3. Run integration tests
# 4. Cleanup resources
```

### Example 3: Query Agent Memory

```python
from agent.memory import AgentMemory

memory = AgentMemory()

# Get relevant context for a new task
task = AgentTask(
    type="terraform",
    description="Deploy Redis cluster"
)

context = await memory.get_relevant_context(task, top_k=5)

print(f"Similar tasks: {context['similar_tasks']}")
print(f"Lessons learned: {context['lessons_learned']}")
print(f"Success rate: {context['historical_success_rate']}")
```

## Development

### Running Tests

```bash
# Unit tests
pytest tests/unit/

# Integration tests (requires LocalStack)
docker-compose -f docker-compose.localstack.yml up -d
pytest tests/integration/

# E2E tests (requires AWS or LocalStack)
pytest tests/e2e/
```

### Code Quality

```bash
# Format code
black agent/ verification/

# Lint
pylint agent/ verification/

# Type check
mypy agent/ verification/
```

## Monitoring

The system includes built-in monitoring:

- **CloudWatch metrics** for AWS resources
- **Agent performance metrics** (success rate, execution time)
- **Cost tracking** and budget alerts
- **Resource inventory** with TTL tracking

## Security

- No hardcoded credentials
- AWS credentials via environment or IAM roles
- Secrets in AWS Secrets Manager
- Least privilege IAM policies
- Network isolation with VPCs
- MFA required for production

## Troubleshooting

### LocalStack Issues

```bash
# Check LocalStack status
docker-compose -f docker-compose.localstack.yml ps

# View logs
docker-compose -f docker-compose.localstack.yml logs

# Reset LocalStack
docker-compose -f docker-compose.localstack.yml down -v
docker-compose -f docker-compose.localstack.yml up -d
```

### Terraform Issues

```bash
# Reset state
terraform init -reconfigure

# Check plan
terraform plan -out=plan.tfplan

# Debug
TF_LOG=DEBUG terraform apply
```

### Agent Issues

```bash
# Check agent logs
tail -f /tmp/agent-orchestrator.log

# View memory database
python -m agent.memory.cli export --output memory.json

# Reset memory
rm -rf ./agent-memory
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

MIT License - see [LICENSE](LICENSE) for details.

## Documentation

- [Design Document](DESIGN.md) - Comprehensive architecture and design
- [Terraform Modules](docs/terraform-modules.md) - Module documentation
- [Agent API](docs/agent-api.md) - Agent system API reference
- [Verification Guide](docs/verification.md) - Testing and verification

## Support

- Issues: [GitHub Issues](https://github.com/your-org/scaffolding/issues)
- Discussions: [GitHub Discussions](https://github.com/your-org/scaffolding/discussions)

---

Built with Claude Code and Terraform
