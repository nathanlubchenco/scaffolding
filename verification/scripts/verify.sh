#!/bin/bash
#
# End-to-end verification workflow
#
# Usage: ./verify.sh [environment] [test-suite]
#   environment: local, dev, staging (default: local)
#   test-suite: all, api, worker, database (default: all)
#

set -e

ENVIRONMENT=${1:-local}
TEST_SUITE=${2:-all}

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🚀 Starting verification workflow${NC}"
echo "Environment: $ENVIRONMENT"
echo "Test suite: $TEST_SUITE"
echo ""

# Phase 1: Unit Tests
echo -e "${YELLOW}📝 Phase 1: Running unit tests...${NC}"
pytest tests/unit/ -v || { echo -e "${RED}Unit tests failed${NC}"; exit 1; }
echo -e "${GREEN}✓ Unit tests passed${NC}"
echo ""

# Phase 2: Build
if [ -d "verification/docker" ]; then
    echo -e "${YELLOW}🔨 Phase 2: Building Docker images...${NC}"
    TAG="verification-$(git rev-parse --short HEAD 2>/dev/null || echo 'latest')"
    # docker build -t test-service:$TAG verification/docker/
    echo -e "${GREEN}✓ Build complete (skipped - no Dockerfile yet)${NC}"
    echo ""
fi

# Phase 3: Infrastructure
if [ "$ENVIRONMENT" = "local" ]; then
    echo -e "${YELLOW}🏠 Phase 3: Starting LocalStack...${NC}"

    # Check if LocalStack is running
    if ! docker-compose -f docker-compose.localstack.yml ps | grep -q "Up"; then
        docker-compose -f docker-compose.localstack.yml up -d
        echo "Waiting for LocalStack to be ready..."
        sleep 10
    fi

    export AWS_ENDPOINT=http://localhost:4566
    export AWS_DEFAULT_REGION=us-east-1
    export AWS_ACCESS_KEY_ID=test
    export AWS_SECRET_ACCESS_KEY=test

    echo -e "${GREEN}✓ LocalStack ready${NC}"
else
    echo -e "${YELLOW}☁️  Phase 3: Using AWS environment: $ENVIRONMENT${NC}"
fi
echo ""

# Phase 4: Integration Tests
echo -e "${YELLOW}🧪 Phase 4: Running integration tests...${NC}"
if [ -d "tests/integration" ]; then
    pytest tests/integration/ -v || { echo -e "${RED}Integration tests failed${NC}"; exit 1; }
    echo -e "${GREEN}✓ Integration tests passed${NC}"
else
    echo -e "${YELLOW}⚠ No integration tests found (tests/integration/)${NC}"
fi
echo ""

# Phase 5: Cleanup
echo -e "${YELLOW}🧹 Phase 5: Cleanup...${NC}"
if [ "$ENVIRONMENT" = "local" ]; then
    # Optionally stop LocalStack
    # docker-compose -f docker-compose.localstack.yml down
    echo "LocalStack left running (use docker-compose down to stop)"
fi
echo -e "${GREEN}✓ Cleanup complete${NC}"
echo ""

echo -e "${GREEN}✅ Verification complete!${NC}"
