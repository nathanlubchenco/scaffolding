# Quick Start Guide

Get up and running with the Agent Scaffolding System in minutes.

## Prerequisites

- Python 3.11+
- Terraform 1.5+
- Docker and Docker Compose
- AWS CLI (optional, for AWS deployment)

## Installation

### 1. Clone and Setup Python Environment

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install in development mode
pip install -e .
```

### 2. Configure Environment

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your settings
# For local development, you can use the defaults
```

## Local Development with LocalStack

### Start LocalStack

```bash
# Start all services (LocalStack, PostgreSQL, ChromaDB)
docker-compose -f docker-compose.localstack.yml up -d

# Check status
docker-compose -f docker-compose.localstack.yml ps

# View logs
docker-compose -f docker-compose.localstack.yml logs -f localstack
```

### Deploy Infrastructure Locally

```bash
cd terraform/environments/dev

# Initialize Terraform
terraform init

# Create terraform.tfvars from example
cp terraform.tfvars.example terraform.tfvars

# Edit terraform.tfvars with your email for alerts
# budget_alert_emails = ["your-email@example.com"]

# Review plan
terraform plan

# Apply (with LocalStack, some features may not work)
# Note: AWS Budgets and Cost Anomaly Detection require real AWS
terraform apply
```

## Using the Agent Orchestrator

### Start the Orchestrator

```bash
# Start with 3 workers
agent-orchestrator start --workers 3

# Or with custom workspace
agent-orchestrator start --workers 3 --workspace /tmp/my-workspace
```

### Submit Tasks (Coming Soon)

```bash
# Submit a Terraform task
agent-orchestrator submit \
  --type terraform \
  --description "Deploy API service" \
  --environment dev \
  --budget 25

# Submit a verification task
agent-orchestrator submit \
  --type verify \
  --description "Run integration tests" \
  --environment dev
```

## Running Verification Tests

```bash
# Run verification workflow locally
cd verification/scripts
./verify.sh local all

# Run specific test suite
./verify.sh local api
```

## AWS Deployment (Real Cloud)

### Prerequisites

```bash
# Configure AWS credentials
aws configure

# Or set environment variables
export AWS_PROFILE=your-profile
export AWS_REGION=us-east-1
```

### Deploy to AWS

```bash
cd terraform/environments/dev

# Make sure you're NOT using LocalStack endpoints
# Comment out any LocalStack-specific configuration in main.tf

# Initialize and apply
terraform init
terraform apply

# Note the outputs
terraform output
```

### Budget Setup

After applying Terraform:

1. Check your email for SNS subscription confirmation
2. Click the confirmation link
3. Budget alerts will now be sent to your email

## Project Structure Overview

```
agent-scaffolding/
├── terraform/           # Infrastructure as Code
│   ├── modules/        # Reusable modules
│   │   ├── budget/    # Cost control ✅
│   │   └── cleanup/   # Resource cleanup ✅
│   └── environments/   # Environment configs
│       └── dev/       # Dev environment ✅
│
├── agent/              # Agent framework
│   ├── orchestrator/  # Task orchestration ✅
│   ├── memory/        # Context storage ✅
│   └── grading/       # Self-grading ✅
│
└── verification/       # Testing framework
    └── scripts/       # Verification workflows ✅
```

## Next Steps

### Implement Additional Modules

1. **Networking Module** (`terraform/modules/networking/`)
   - VPC, subnets, security groups
   - NAT gateway, internet gateway
   - Network ACLs

2. **Compute Module** (`terraform/modules/compute/`)
   - EC2 instances
   - Auto-scaling groups
   - Load balancers

3. **Database Module** (`terraform/modules/database/`)
   - RDS instances
   - DynamoDB tables
   - ElastiCache

### Enhance Agent System

1. **Worker Implementation**
   - Actual Claude Code headless mode integration
   - Message queue for task distribution
   - Worker health monitoring

2. **Memory Enhancements**
   - Graph database for relationships
   - Time-series metrics storage
   - Advanced context retrieval

3. **Self-Improvement**
   - Prompt optimization
   - Strategy adjustment
   - Performance analytics

### Add Verification

1. **Docker Services**
   - Example API service
   - Background worker
   - Database migrations

2. **Test Suites**
   - Unit tests
   - Integration tests
   - E2E tests with real infrastructure

3. **CI/CD**
   - GitHub Actions workflows
   - Automated testing
   - Deployment pipelines

## Troubleshooting

### LocalStack Issues

```bash
# Reset LocalStack
docker-compose -f docker-compose.localstack.yml down -v
docker-compose -f docker-compose.localstack.yml up -d

# Check logs
docker-compose -f docker-compose.localstack.yml logs localstack
```

### Terraform Issues

```bash
# Reset state
rm -rf .terraform .terraform.lock.hcl
terraform init

# Debug mode
TF_LOG=DEBUG terraform apply
```

### Python Issues

```bash
# Reinstall dependencies
pip install --force-reinstall -r requirements.txt

# Check package versions
pip list | grep agent-scaffolding
```

## Resources

- [Design Document](DESIGN.md) - Comprehensive architecture
- [README](README.md) - Full documentation
- [Terraform Modules](terraform/modules/) - Module documentation
- [Examples](examples/) - Usage examples (coming soon)

## Getting Help

- Check the [troubleshooting section](README.md#troubleshooting) in README
- Review [DESIGN.md](DESIGN.md) for architecture details
- Open an issue on GitHub

## What's Working

✅ **Currently Implemented:**
- Terraform budget module with cost control
- Terraform cleanup module with Lambda
- Dev environment configuration
- Agent orchestrator framework
- Memory storage system
- Self-grading system
- Basic CLI

⏳ **Coming Soon:**
- Claude Code headless integration
- Additional Terraform modules (networking, compute, database)
- Docker-based verification
- E2E testing workflows
- Self-improvement loops

🔮 **Future Enhancements:**
- Multi-region support
- Advanced cost optimization
- ML-based performance prediction
- Collaborative multi-agent workflows

---

**Ready to build autonomous infrastructure?** Start with the local development setup above!
