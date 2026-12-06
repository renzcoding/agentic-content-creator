"""Provide application-level task management use cases."""

from collections.abc import Iterable

from app.tasks.business_task import BusinessTask
from app.tasks.task_execution_coordinator import TaskExecutionCoordinator
from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_plan import TaskPlan
from app.tasks.task_planner import TaskPlanner
from app.tasks.task_registry import TaskRegistry


class TaskApplicationService:
    """Coordinate task creation, planning, and execution use cases."""

    def __init__(
        self,
        task_registry: TaskRegistry,
        task_planner: TaskPlanner,
        task_execution_coordinator: TaskExecutionCoordinator,
    ) -> None:
        """Initialize the service with shared application dependencies."""
        if not isinstance(task_registry, TaskRegistry):
            raise TypeError("Task registry must be a TaskRegistry.")

        if not isinstance(task_planner, TaskPlanner):
            raise TypeError("Task planner must be a TaskPlanner.")

        if not isinstance(
            task_execution_coordinator,
            TaskExecutionCoordinator,
        ):
            raise TypeError(
                "Task execution coordinator must be a "
                "TaskExecutionCoordinator."
            )

        self._task_registry = task_registry
        self._task_planner = task_planner
        self._task_execution_coordinator = task_execution_coordinator

    def create_task(
        self,
        description: str,
        priority: int = 3,
    ) -> BusinessTask:
        """Create and register a new business task."""
        task = BusinessTask(
            description=description,
            priority=priority,
        )
        self._task_registry.register(task)

        return task

    def plan_task(
        self,
        task_id: str,
        required_capability_ids: Iterable[str],
    ) -> TaskPlan:
        """Plan eligible Agents for an existing registered task."""
        task = self._get_registered_task(task_id)

        return self._task_planner.plan(
            task=task,
            required_capability_ids=required_capability_ids,
        )

    def execute_task(
        self,
        task_id: str,
        plan: TaskPlan,
    ) -> TaskExecutionResult:
        """Execute an existing registered task using its plan."""
        return self._task_execution_coordinator.execute_registered(
            task_id=task_id,
            plan=plan,
        )

    def _get_registered_task(self, task_id: str) -> BusinessTask:
        """Retrieve a registered task or raise LookupError."""
        task = self._task_registry.get(task_id)

        if task is None:
            raise LookupError(f"Task '{task_id}' is not registered.")

        return task
