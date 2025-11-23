"""
Agent Scaffolding System

A comprehensive framework for autonomous agent operations with infrastructure
deployment capabilities.
"""

__version__ = "0.1.0"
__author__ = "Agent Scaffolding Team"

from agent.orchestrator import AgentOrchestrator, AgentTask, TaskStatus
from agent.memory import AgentMemory
from agent.grading import SelfGrader

__all__ = [
    "AgentOrchestrator",
    "AgentTask",
    "TaskStatus",
    "AgentMemory",
    "SelfGrader",
]
