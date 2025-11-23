"""
Agent memory system using vector database for semantic search
"""

import json
import logging
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path

try:
    import chromadb
    from chromadb.config import Settings

    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    logging.warning("ChromaDB not available. Memory system will use fallback storage.")


logger = logging.getLogger(__name__)


class AgentMemory:
    """
    Persistent memory system for agent operations

    Uses ChromaDB for vector-based semantic search to find
    relevant context from past task executions.
    """

    def __init__(self, storage_path: str = "./agent-memory"):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)

        if CHROMA_AVAILABLE:
            self._init_chroma()
        else:
            self._init_fallback()

    def _init_chroma(self):
        """Initialize ChromaDB for vector storage"""
        try:
            self.chroma_client = chromadb.Client(
                Settings(
                    chroma_db_impl="duckdb+parquet",
                    persist_directory=str(self.storage_path),
                )
            )

            # Collections for different memory types
            self.task_memory = self.chroma_client.get_or_create_collection("tasks")
            self.lesson_memory = self.chroma_client.get_or_create_collection("lessons")
            self.context_memory = self.chroma_client.get_or_create_collection("contexts")

            logger.info("ChromaDB initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize ChromaDB: {str(e)}")
            self._init_fallback()

    def _init_fallback(self):
        """Initialize fallback JSON-based storage"""
        self.fallback_mode = True
        self.tasks_file = self.storage_path / "tasks.json"
        self.lessons_file = self.storage_path / "lessons.json"

        # Load existing data
        self.tasks_data = self._load_json(self.tasks_file)
        self.lessons_data = self._load_json(self.lessons_file)

        logger.info("Fallback JSON storage initialized")

    def _load_json(self, file_path: Path) -> List[Dict]:
        """Load JSON data from file"""
        if file_path.exists():
            try:
                with open(file_path, "r") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load {file_path}: {str(e)}")

        return []

    def _save_json(self, file_path: Path, data: List[Dict]):
        """Save JSON data to file"""
        try:
            with open(file_path, "w") as f:
                json.dump(data, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to save {file_path}: {str(e)}")

    async def store_task_result(self, task):
        """Store task execution result"""
        from agent.orchestrator.models import AgentTask

        doc = self._task_to_document(task)

        metadata = {
            "task_id": task.id,
            "type": task.type,
            "status": task.status.value,
            "timestamp": datetime.utcnow().isoformat(),
            "success": task.status.value == "completed",
            "worker": task.assigned_worker,
        }

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                self.task_memory.add(
                    documents=[doc], metadatas=[metadata], ids=[task.id]
                )
                logger.debug(f"Stored task {task.id} in ChromaDB")
            except Exception as e:
                logger.error(f"Failed to store task in ChromaDB: {str(e)}")
        else:
            # Fallback storage
            self.tasks_data.append({"document": doc, "metadata": metadata})
            self._save_json(self.tasks_file, self.tasks_data)
            logger.debug(f"Stored task {task.id} in fallback storage")

    async def get_relevant_context(self, task, top_k: int = 5) -> Dict:
        """Retrieve relevant context for a task"""

        similar_tasks = []
        lessons_learned = []

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                # Query for similar tasks
                query = self._task_to_document(task)
                results = self.task_memory.query(
                    query_texts=[query],
                    n_results=min(top_k, self.task_memory.count()),
                    where={"type": task.type},
                )

                if results and results["documents"]:
                    similar_tasks = results["documents"][0]

                # Get relevant lessons
                lessons_learned = self._get_relevant_lessons(task)

            except Exception as e:
                logger.error(f"Failed to query ChromaDB: {str(e)}")

        else:
            # Fallback: simple keyword matching
            query_text = task.description.lower()
            similar_tasks = [
                t["document"]
                for t in self.tasks_data
                if t["metadata"]["type"] == task.type
                and any(
                    word in t["document"].lower()
                    for word in query_text.split()
                )
            ][:top_k]

            lessons_learned = [
                l["lesson"]
                for l in self.lessons_data
                if l.get("task_type") == task.type
            ][:3]

        return {
            "similar_tasks": similar_tasks,
            "lessons_learned": lessons_learned,
            "historical_success_rate": self._calculate_success_rate(task.type),
            "common_pitfalls": self._get_common_pitfalls(task.type),
        }

    def _get_relevant_lessons(self, task) -> List[str]:
        """Get lessons learned for similar tasks"""

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                results = self.lesson_memory.query(
                    query_texts=[task.description],
                    n_results=min(3, self.lesson_memory.count()),
                    where={"task_type": task.type},
                )

                return results["documents"][0] if results and results["documents"] else []

            except Exception as e:
                logger.error(f"Failed to query lessons: {str(e)}")

        return []

    def _task_to_document(self, task) -> str:
        """Convert task to searchable document"""
        return f"""
Task: {task.description}
Type: {task.type}
Context: {json.dumps(task.context)}
Result: {json.dumps(task.result) if task.result else 'N/A'}
"""

    def _calculate_success_rate(self, task_type: str) -> float:
        """Calculate historical success rate for task type"""

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                # Query all tasks of this type
                results = self.task_memory.get(where={"type": task_type})

                if not results or not results["metadatas"]:
                    return 0.0

                total = len(results["metadatas"])
                successful = sum(
                    1 for m in results["metadatas"] if m.get("success", False)
                )

                return successful / total if total > 0 else 0.0

            except Exception as e:
                logger.error(f"Failed to calculate success rate: {str(e)}")

        else:
            # Fallback calculation
            tasks_of_type = [
                t for t in self.tasks_data if t["metadata"]["type"] == task_type
            ]

            if not tasks_of_type:
                return 0.0

            successful = sum(1 for t in tasks_of_type if t["metadata"].get("success"))
            return successful / len(tasks_of_type)

        return 0.0

    def _get_common_pitfalls(self, task_type: str) -> List[str]:
        """Get common failure patterns for task type"""

        pitfalls = []

        if hasattr(self, "fallback_mode"):
            # Simple extraction from lessons
            for lesson in self.lessons_data:
                if lesson.get("task_type") == task_type:
                    pitfalls.extend(lesson.get("issues", []))

        return pitfalls[:5]  # Return top 5

    async def store_lesson(self, lesson: Dict):
        """Store a learned lesson"""

        doc = f"""
Task type: {lesson['task_type']}
Issues encountered: {', '.join(lesson['issues'])}
Recommendations: {', '.join(lesson['recommendations'])}
"""

        lesson_id = f"lesson-{datetime.utcnow().timestamp()}"

        metadata = {
            "task_type": lesson["task_type"],
            "timestamp": datetime.utcnow().isoformat(),
            "issue_count": len(lesson["issues"]),
        }

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                self.lesson_memory.add(
                    documents=[doc], metadatas=[metadata], ids=[lesson_id]
                )
                logger.debug(f"Stored lesson {lesson_id} in ChromaDB")
            except Exception as e:
                logger.error(f"Failed to store lesson: {str(e)}")
        else:
            # Fallback storage
            self.lessons_data.append(
                {"lesson_id": lesson_id, "lesson": doc, **lesson, **metadata}
            )
            self._save_json(self.lessons_file, self.lessons_data)
            logger.debug(f"Stored lesson {lesson_id} in fallback storage")

    async def store_grade(self, task_id: str, grade: Dict):
        """Store grading result"""

        # Store as metadata update or separate collection
        logger.debug(f"Stored grade for task {task_id}: {grade.get('overall_score')}")

    async def export_knowledge_base(self, output_path: str):
        """Export all learned knowledge to file"""

        knowledge = {
            "export_time": datetime.utcnow().isoformat(),
            "tasks": [],
            "lessons": [],
        }

        if CHROMA_AVAILABLE and not hasattr(self, "fallback_mode"):
            try:
                knowledge["tasks"] = self.task_memory.get()
                knowledge["lessons"] = self.lesson_memory.get()
            except Exception as e:
                logger.error(f"Failed to export from ChromaDB: {str(e)}")
        else:
            knowledge["tasks"] = self.tasks_data
            knowledge["lessons"] = self.lessons_data

        with open(output_path, "w") as f:
            json.dump(knowledge, f, indent=2, default=str)

        logger.info(f"Knowledge base exported to {output_path}")

    async def import_knowledge_base(self, input_path: str):
        """Import knowledge from file"""

        with open(input_path, "r") as f:
            knowledge = json.load(f)

        # TODO: Import tasks and lessons into appropriate collections

        logger.info(f"Knowledge base imported from {input_path}")
