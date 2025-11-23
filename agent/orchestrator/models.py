"""
Data models for agent orchestration
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any
from datetime import datetime


class TaskStatus(Enum):
    """Task execution status"""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(Enum):
    """Types of tasks the agent can perform"""

    TERRAFORM = "terraform"
    VERIFY = "verify"
    ANALYZE = "analyze"
    DOCUMENT = "document"
    TEST = "test"
    DEPLOY = "deploy"


@dataclass
class AgentTask:
    """
    Represents a task to be executed by an agent worker

    Attributes:
        id: Unique task identifier
        type: Type of task (terraform, verify, etc.)
        description: Human-readable task description
        context: Task-specific context and parameters
        priority: Task priority (higher = more urgent)
        dependencies: List of task IDs that must complete first
        status: Current task status
        assigned_worker: ID of the worker executing this task
        result: Task execution result (populated on completion)
        attempts: Number of execution attempts
        created_at: Task creation timestamp
        started_at: Task start timestamp
        completed_at: Task completion timestamp
        error: Error message if task failed
    """

    id: str
    type: str
    description: str
    context: Dict[str, Any]
    priority: int = 0
    dependencies: List[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    assigned_worker: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    attempts: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert task to dictionary"""
        return {
            "id": self.id,
            "type": self.type,
            "description": self.description,
            "context": self.context,
            "priority": self.priority,
            "dependencies": self.dependencies,
            "status": self.status.value,
            "assigned_worker": self.assigned_worker,
            "result": self.result,
            "attempts": self.attempts,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "error": self.error,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentTask":
        """Create task from dictionary"""
        return cls(
            id=data["id"],
            type=data["type"],
            description=data["description"],
            context=data["context"],
            priority=data.get("priority", 0),
            dependencies=data.get("dependencies", []),
            status=TaskStatus(data.get("status", "pending")),
            assigned_worker=data.get("assigned_worker"),
            result=data.get("result"),
            attempts=data.get("attempts", 0),
            created_at=datetime.fromisoformat(data["created_at"])
            if "created_at" in data
            else datetime.utcnow(),
            started_at=datetime.fromisoformat(data["started_at"])
            if data.get("started_at")
            else None,
            completed_at=datetime.fromisoformat(data["completed_at"])
            if data.get("completed_at")
            else None,
            error=data.get("error"),
            metadata=data.get("metadata", {}),
        )


@dataclass
class WorkerStatus:
    """Status of a Claude Code worker"""

    worker_id: str
    is_busy: bool
    current_task_id: Optional[str] = None
    tasks_completed: int = 0
    tasks_failed: int = 0
    uptime_seconds: float = 0
    last_heartbeat: Optional[datetime] = None


@dataclass
class OrchestratorConfig:
    """Configuration for the agent orchestrator"""

    num_workers: int = 3
    workspace_base_dir: str = "/tmp/agent-workspace"
    max_task_retries: int = 3
    task_timeout_seconds: int = 3600
    heartbeat_interval_seconds: int = 30
    enable_metrics: bool = True
    metrics_port: int = 8080
    log_level: str = "INFO"
