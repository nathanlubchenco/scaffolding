"""
Main orchestrator for managing Claude Code workers
"""

import asyncio
import logging
import subprocess
import json
from typing import List, Dict, Optional, Set
from datetime import datetime, timedelta
from pathlib import Path

from agent.orchestrator.models import (
    AgentTask,
    TaskStatus,
    WorkerStatus,
    OrchestratorConfig,
)
from agent.memory import AgentMemory
from agent.grading import SelfGrader


logger = logging.getLogger(__name__)


class ClaudeCodeWorker:
    """Manages a single Claude Code instance in headless mode"""

    def __init__(self, worker_id: str, workspace_dir: str):
        self.worker_id = worker_id
        self.workspace_dir = Path(workspace_dir)
        self.process: Optional[subprocess.Popen] = None
        self.is_busy = False
        self.current_task: Optional[AgentTask] = None
        self.tasks_completed = 0
        self.tasks_failed = 0
        self.started_at: Optional[datetime] = None

    async def start(self):
        """Start Claude Code in headless mode"""
        logger.info(f"Starting worker {self.worker_id}")

        # Create workspace directory
        self.workspace_dir.mkdir(parents=True, exist_ok=True)

        # Note: Actual Claude Code headless mode integration would go here
        # For now, this is a placeholder that demonstrates the architecture

        # Example command (when Claude Code headless mode is available):
        # cmd = [
        #     "claude-code",
        #     "--headless",
        #     "--workspace", str(self.workspace_dir),
        #     "--session-id", self.worker_id,
        #     "--output-format", "json"
        # ]

        # For demonstration, we'll use a mock worker process
        logger.info(f"Worker {self.worker_id} started with workspace {self.workspace_dir}")
        self.started_at = datetime.utcnow()

    async def execute_task(self, task: AgentTask) -> Dict:
        """Execute a task using Claude Code"""
        self.is_busy = True
        self.current_task = task

        try:
            logger.info(f"Worker {self.worker_id} executing task {task.id}: {task.description}")

            # Build prompt from task
            prompt = self._build_prompt(task)

            # TODO: Send to Claude Code via stdin/API
            # For now, simulate execution
            result = await self._simulate_execution(task, prompt)

            self.tasks_completed += 1
            return result

        except Exception as e:
            logger.error(f"Worker {self.worker_id} failed task {task.id}: {str(e)}")
            self.tasks_failed += 1
            raise

        finally:
            self.is_busy = False
            self.current_task = None

    def _build_prompt(self, task: AgentTask) -> str:
        """Build a detailed prompt for Claude Code"""

        # Base prompt templates by task type
        prompts = {
            "terraform": f"""
Deploy infrastructure using Terraform for: {task.description}

Context: {json.dumps(task.context, indent=2)}

Required steps:
1. Review existing Terraform modules in terraform/modules/
2. Create or modify Terraform configuration
3. Validate with terraform plan
4. Check estimated costs against budget: ${task.context.get('budget_limit', 50)}
5. If costs are acceptable, apply with terraform apply
6. Record created resources in DynamoDB inventory table
7. Tag all resources with:
   - Environment: {task.context.get('environment', 'dev')}
   - Project: agent-scaffolding
   - TTL: {task.context.get('ttl_hours', 24)} hours from now
   - Owner: agent
8. Output resource details and estimated costs

Budget limit: ${task.context.get('budget_limit', 50)}
Environment: {task.context.get('environment', 'dev')}

IMPORTANT: Do not proceed if estimated costs exceed budget limit.
            """,
            "verify": f"""
Run end-to-end verification workflow for: {task.description}

Context: {json.dumps(task.context, indent=2)}

Required steps:
1. Build Docker image for service: {task.context.get('service_name')}
2. Deploy test infrastructure using Terraform
3. Deploy service containers to test environment
4. Wait for services to be healthy (check /health endpoint)
5. Run integration test suite: {task.context.get('test_suite', 'all')}
6. Collect test results and coverage metrics
7. Cleanup all test resources using terraform destroy
8. Report results including:
   - Tests passed/failed
   - Coverage percentage
   - Performance metrics
   - Any errors or warnings

Test suite: {task.context.get('test_suite', 'all')}
Cleanup required: Yes (critical - do not leave resources running)
            """,
            "analyze": f"""
Analyze codebase for: {task.description}

Context: {json.dumps(task.context, indent=2)}

Provide comprehensive analysis including:
1. Architecture overview and component diagram
2. Code quality assessment
3. Potential bugs or issues
4. Security concerns (check OWASP top 10)
5. Performance optimization opportunities
6. Best practices compliance
7. Technical debt assessment
8. Recommendations for improvement

Focus areas: {task.context.get('focus_areas', 'all')}
            """,
        }

        base_prompt = prompts.get(task.type, task.description)

        # Add context from memory if available
        if "memory" in task.context:
            memory_context = task.context["memory"]
            base_prompt += f"\n\n## Relevant Context from Memory:\n"

            if memory_context.get("similar_tasks"):
                base_prompt += "\n### Similar Tasks:\n"
                for similar in memory_context["similar_tasks"][:3]:
                    base_prompt += f"- {similar}\n"

            if memory_context.get("lessons_learned"):
                base_prompt += "\n### Lessons Learned:\n"
                for lesson in memory_context["lessons_learned"][:3]:
                    base_prompt += f"- {lesson}\n"

        return base_prompt

    async def _simulate_execution(self, task: AgentTask, prompt: str) -> Dict:
        """Simulate task execution (placeholder for actual implementation)"""

        # Simulate some work
        await asyncio.sleep(2)

        # Return a mock result
        return {
            "success": True,
            "message": f"Task {task.id} completed successfully",
            "execution_time": 2.0,
            "worker_id": self.worker_id,
        }

    async def shutdown(self):
        """Gracefully shutdown the worker"""
        logger.info(f"Shutting down worker {self.worker_id}")

        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.process.kill()

    def get_status(self) -> WorkerStatus:
        """Get current worker status"""
        uptime = (
            (datetime.utcnow() - self.started_at).total_seconds()
            if self.started_at
            else 0
        )

        return WorkerStatus(
            worker_id=self.worker_id,
            is_busy=self.is_busy,
            current_task_id=self.current_task.id if self.current_task else None,
            tasks_completed=self.tasks_completed,
            tasks_failed=self.tasks_failed,
            uptime_seconds=uptime,
            last_heartbeat=datetime.utcnow(),
        )


class AgentOrchestrator:
    """Main orchestrator for managing multiple Claude Code workers"""

    def __init__(self, config: Optional[OrchestratorConfig] = None):
        self.config = config or OrchestratorConfig()
        self.workers: List[ClaudeCodeWorker] = []
        self.task_queue: List[AgentTask] = []
        self.completed_tasks: List[AgentTask] = []
        self.failed_tasks: List[AgentTask] = []
        self.task_map: Dict[str, AgentTask] = {}
        self.memory = AgentMemory()
        self.grader = SelfGrader()
        self.running = False

    async def initialize(self):
        """Initialize worker pool"""
        logger.info(f"Initializing orchestrator with {self.config.num_workers} workers")

        for i in range(self.config.num_workers):
            worker = ClaudeCodeWorker(
                worker_id=f"worker-{i}",
                workspace_dir=f"{self.config.workspace_base_dir}-{i}",
            )
            await worker.start()
            self.workers.append(worker)

        logger.info("All workers initialized")

    async def submit_task(self, task: AgentTask):
        """Submit a task to the orchestrator"""
        logger.info(f"Submitting task {task.id}: {task.description}")

        self.task_queue.append(task)
        self.task_map[task.id] = task

        # Trigger scheduling
        if self.running:
            asyncio.create_task(self._schedule_tasks())

    async def start(self):
        """Start the orchestrator"""
        logger.info("Starting orchestrator")
        self.running = True

        # Start scheduling loop
        asyncio.create_task(self._scheduling_loop())

    async def _scheduling_loop(self):
        """Main scheduling loop"""
        while self.running:
            await self._schedule_tasks()
            await asyncio.sleep(1)  # Check for new tasks every second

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
            task.started_at = datetime.utcnow()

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
        # Sort by priority (highest first)
        sorted_tasks = sorted(self.task_queue, key=lambda t: t.priority, reverse=True)

        for task in sorted_tasks:
            if task.status == TaskStatus.PENDING:
                # Check dependencies
                deps_complete = all(
                    self._is_task_complete(dep_id) for dep_id in task.dependencies
                )

                if deps_complete:
                    self.task_queue.remove(task)
                    return task

        return None

    def _is_task_complete(self, task_id: str) -> bool:
        """Check if a task is complete"""
        task = self.task_map.get(task_id)
        return task and task.status == TaskStatus.COMPLETED

    async def _execute_task(self, worker: ClaudeCodeWorker, task: AgentTask):
        """Execute a task and handle result"""
        try:
            # Add context from memory
            task.context["memory"] = await self.memory.get_relevant_context(task)

            # Execute
            result = await worker.execute_task(task)

            # Update task
            task.status = TaskStatus.COMPLETED
            task.result = result
            task.completed_at = datetime.utcnow()
            self.completed_tasks.append(task)

            # Store in memory
            await self.memory.store_task_result(task)

            # Grade the result
            grade = await self.grader.grade_task_result(task)
            await self.memory.store_grade(task.id, grade)

            logger.info(
                f"Task {task.id} completed with score {grade['overall_score']:.2f}"
            )

            # Learn from result if grade is low
            if grade["overall_score"] < 0.7:
                await self._improve_from_failure(task, grade)

            # Schedule dependent tasks
            await self._schedule_tasks()

        except Exception as e:
            logger.error(f"Task {task.id} failed: {str(e)}", exc_info=True)

            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.attempts += 1

            # Retry logic
            if task.attempts < self.config.max_task_retries:
                logger.info(f"Retrying task {task.id} (attempt {task.attempts})")
                task.status = TaskStatus.PENDING
                self.task_queue.append(task)
                await self._schedule_tasks()
            else:
                logger.error(f"Task {task.id} failed after {task.attempts} attempts")
                self.failed_tasks.append(task)

    async def _improve_from_failure(self, task: AgentTask, grade: Dict):
        """Learn from failed tasks and improve"""
        issues = grade.get("issues", [])

        # Store lessons learned
        await self.memory.store_lesson(
            {
                "task_type": task.type,
                "issues": issues,
                "context": task.context,
                "recommendations": grade.get("recommendations", []),
            }
        )

        logger.info(f"Stored lessons from task {task.id}: {len(issues)} issues identified")

    async def shutdown(self):
        """Shutdown all workers"""
        logger.info("Shutting down orchestrator")
        self.running = False

        for worker in self.workers:
            await worker.shutdown()

        logger.info("All workers shut down")

    def get_status(self) -> Dict:
        """Get orchestrator status"""
        return {
            "running": self.running,
            "workers": [worker.get_status().__dict__ for worker in self.workers],
            "pending_tasks": len(self.task_queue),
            "completed_tasks": len(self.completed_tasks),
            "failed_tasks": len(self.failed_tasks),
        }
