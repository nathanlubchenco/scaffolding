"""
Self-grading system for evaluating agent task performance
"""

import logging
from typing import Dict, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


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

    def _initialize_criteria(self) -> Dict[str, list]:
        """Define grading criteria by task type"""

        return {
            "terraform": [
                GradingCriteria("success", 0.3, self._grade_success),
                GradingCriteria("efficiency", 0.2, self._grade_efficiency),
                GradingCriteria("cost", 0.2, self._grade_cost),
                GradingCriteria("best_practices", 0.15, self._grade_best_practices),
                GradingCriteria("security", 0.15, self._grade_security),
            ],
            "verify": [
                GradingCriteria("success", 0.3, self._grade_success),
                GradingCriteria("coverage", 0.25, self._grade_test_coverage),
                GradingCriteria("efficiency", 0.2, self._grade_efficiency),
                GradingCriteria("cleanup", 0.15, self._grade_cleanup),
                GradingCriteria("accuracy", 0.1, self._grade_accuracy),
            ],
            "analyze": [
                GradingCriteria("success", 0.4, self._grade_success),
                GradingCriteria("completeness", 0.3, self._grade_completeness),
                GradingCriteria("accuracy", 0.3, self._grade_accuracy),
            ],
        }

    async def grade_task_result(self, task) -> Dict:
        """Grade a completed task"""
        from agent.orchestrator.models import TaskStatus

        criteria = self.criteria.get(task.type, [])

        if not criteria:
            # Default grading for unknown task types
            criteria = [GradingCriteria("success", 1.0, self._grade_success)]

        scores = {}
        issues = []
        recommendations = []

        for criterion in criteria:
            try:
                score, detail = await criterion.evaluator(task)

                scores[criterion.name] = {
                    "score": score,
                    "weight": criterion.weight,
                    "detail": detail,
                }

                if score < 0.7:  # Below threshold
                    if detail.get("issue"):
                        issues.append(f"{criterion.name}: {detail['issue']}")
                    if detail.get("recommendation"):
                        recommendations.append(detail["recommendation"])

            except Exception as e:
                logger.error(f"Failed to grade {criterion.name}: {str(e)}")
                scores[criterion.name] = {
                    "score": 0.5,
                    "weight": criterion.weight,
                    "detail": {"issue": str(e)},
                }

        # Calculate weighted score
        total_score = sum(s["score"] * s["weight"] for s in scores.values())

        return {
            "task_id": task.id,
            "overall_score": total_score,
            "scores": scores,
            "issues": issues,
            "recommendations": list(filter(None, recommendations)),
            "passed": total_score >= 0.7,
        }

    async def _grade_success(self, task) -> Tuple[float, Dict]:
        """Grade based on task success"""
        from agent.orchestrator.models import TaskStatus

        if task.status == TaskStatus.COMPLETED and task.result and task.result.get("success"):
            return 1.0, {"issue": None}
        elif task.status == TaskStatus.FAILED:
            return 0.0, {
                "issue": f"Task failed: {task.error}",
                "recommendation": "Review error logs and retry with adjustments",
            }
        else:
            return 0.5, {"issue": "Task incomplete or status unclear"}

    async def _grade_efficiency(self, task) -> Tuple[float, Dict]:
        """Grade based on execution efficiency"""

        if not task.result:
            return 0.0, {"issue": "No result to evaluate"}

        execution_time = task.result.get("execution_time", 0)

        # Define expected times by task type (in seconds)
        expected_times = {
            "terraform": 600,  # 10 minutes
            "verify": 1800,  # 30 minutes
            "analyze": 300,  # 5 minutes
        }

        expected = expected_times.get(task.type, 600)

        if execution_time <= expected:
            score = 1.0
            detail = {"issue": None}
        elif execution_time <= expected * 1.5:
            score = 0.7
            detail = {
                "issue": f"Took {execution_time}s (expected ~{expected}s)",
                "recommendation": "Optimize workflow to reduce execution time",
            }
        else:
            score = 0.4
            detail = {
                "issue": f"Significantly slower: {execution_time}s vs {expected}s expected",
                "recommendation": "Review for bottlenecks and optimize critical path",
            }

        return score, detail

    async def _grade_cost(self, task) -> Tuple[float, Dict]:
        """Grade based on cost efficiency"""

        if task.type != "terraform":
            return 1.0, {"issue": None}

        if not task.result:
            return 0.5, {"issue": "No cost data available"}

        actual_cost = task.result.get("cost_estimate", 0)
        budget = task.context.get("budget_limit", 50)

        if actual_cost <= budget * 0.8:
            score = 1.0
            detail = {"issue": None}
        elif actual_cost <= budget:
            score = 0.8
            detail = {
                "issue": f"Near budget limit (${actual_cost} / ${budget})",
                "recommendation": "Consider optimizing resource selection",
            }
        else:
            score = 0.0
            detail = {
                "issue": f"Exceeded budget (${actual_cost} > ${budget})",
                "recommendation": "Must reduce resource costs or increase budget",
            }

        return score, detail

    async def _grade_best_practices(self, task) -> Tuple[float, Dict]:
        """Grade adherence to best practices"""

        issues = []

        if task.type == "terraform":
            result = task.result or {}
            resources = result.get("resources_created", [])

            # Check for proper tagging (simplified check)
            if resources and not result.get("all_tagged", True):
                issues.append("Resources missing required tags")

            # Check module usage
            if len(resources) > 5 and not result.get("uses_modules", False):
                issues.append("Should use modules for complex deployments")

        if not issues:
            return 1.0, {"issue": None}
        else:
            return 0.6, {
                "issue": "; ".join(issues),
                "recommendation": "Review best practices documentation",
            }

    async def _grade_security(self, task) -> Tuple[float, Dict]:
        """Grade security posture"""

        security_issues = []

        if task.type == "terraform":
            result = task.result or {}

            # Check for common security issues
            if result.get("has_public_access", False):
                security_issues.append("Resources have public access enabled")

            if result.get("unencrypted_storage", False):
                security_issues.append("Storage resources are not encrypted")

        if not security_issues:
            return 1.0, {"issue": None}
        else:
            return 0.3, {
                "issue": "; ".join(security_issues),
                "recommendation": "Fix security issues immediately",
            }

    async def _grade_test_coverage(self, task) -> Tuple[float, Dict]:
        """Grade test coverage"""

        if task.type != "verify":
            return 1.0, {"issue": None}

        if not task.result:
            return 0.0, {"issue": "No test results available"}

        coverage = task.result.get("coverage_percent", 0)

        if coverage >= 80:
            return 1.0, {"issue": None}
        elif coverage >= 60:
            return 0.7, {
                "issue": f"Coverage at {coverage}% (target: 80%)",
                "recommendation": "Add tests for uncovered code paths",
            }
        else:
            return 0.4, {
                "issue": f"Low coverage: {coverage}%",
                "recommendation": "Significantly expand test suite",
            }

    async def _grade_cleanup(self, task) -> Tuple[float, Dict]:
        """Grade resource cleanup"""

        if not task.result:
            return 0.5, {"issue": "No cleanup data available"}

        cleanup_complete = task.result.get("cleanup_complete", False)

        if cleanup_complete:
            return 1.0, {"issue": None}
        else:
            return 0.0, {
                "issue": "Resources not cleaned up",
                "recommendation": "Ensure all test resources are destroyed",
            }

    async def _grade_accuracy(self, task) -> Tuple[float, Dict]:
        """Grade test or analysis accuracy"""

        if not task.result:
            return 0.5, {"issue": "No accuracy data available"}

        false_positives = task.result.get("false_positives", 0)
        false_negatives = task.result.get("false_negatives", 0)

        if false_positives == 0 and false_negatives == 0:
            return 1.0, {"issue": None}
        else:
            return 0.6, {
                "issue": f"FP: {false_positives}, FN: {false_negatives}",
                "recommendation": "Review and improve test assertions or analysis logic",
            }

    async def _grade_completeness(self, task) -> Tuple[float, Dict]:
        """Grade completeness of analysis or documentation"""

        if not task.result:
            return 0.0, {"issue": "No result to evaluate"}

        # Check for expected sections/components
        required_sections = task.context.get("required_sections", [])
        result_sections = task.result.get("sections", [])

        if not required_sections:
            # No specific requirements, assume complete
            return 1.0, {"issue": None}

        missing = set(required_sections) - set(result_sections)

        if not missing:
            return 1.0, {"issue": None}
        elif len(missing) <= len(required_sections) * 0.2:  # Up to 20% missing
            return 0.7, {
                "issue": f"Missing sections: {', '.join(missing)}",
                "recommendation": "Add missing sections for completeness",
            }
        else:
            return 0.4, {
                "issue": f"Incomplete: missing {len(missing)} sections",
                "recommendation": "Significantly expand analysis coverage",
            }
