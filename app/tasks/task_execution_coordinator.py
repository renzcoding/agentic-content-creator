"""Coordinate business task routing and synchronous Agent execution."""

from app.core.agent_registry import AgentRegistry
from app.tasks.business_task import BusinessTask
from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_execution_status import TaskExecutionStatus
from app.tasks.task_plan import TaskPlan
from app.tasks.task_registry import TaskRegistry
from app.tasks.task_router import TaskRouter
from app.tasks.task_status import TaskStatus


class TaskExecutionCoordinator:
    """Coordinate task lifecycle transitions and Agent execution."""

    def __init__(
        self,
        task_router: TaskRouter,
        agent_registry: AgentRegistry,
        task_registry: TaskRegistry | None = None,
    ) -> None:
        """Initialize the coordinator with routing and registry dependencies."""
        if not isinstance(task_router, TaskRouter):
            raise TypeError("Task router must be a TaskRouter instance.")

        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("Agent registry must be an AgentRegistry instance.")

        if task_registry is not None and not isinstance(
            task_registry,
            TaskRegistry,
        ):
            raise TypeError("Task registry must be a TaskRegistry instance.")

        self._task_router = task_router
        self._agent_registry = agent_registry
        self._task_registry = task_registry

    def execute_registered(
        self,
        task_id: str,
        plan: TaskPlan,
    ) -> TaskExecutionResult:
        """Retrieve a registered task and execute it using the supplied plan."""
        if self._task_registry is None:
            raise RuntimeError(
                "A TaskRegistry dependency is required for registered execution."
            )

        task = self._task_registry.get(task_id)

        if task is None:
            raise LookupError(
                f"Task '{task_id}' is not registered."
            )

        return self.execute(task, plan)

    def execute(
        self,
        task: BusinessTask,
        plan: TaskPlan,
    ) -> TaskExecutionResult:
        """Route and synchronously execute a pending business task."""
        if not isinstance(task, BusinessTask):
            raise TypeError("Task must be a BusinessTask instance.")

        if not isinstance(plan, TaskPlan):
            raise TypeError("Plan must be a TaskPlan instance.")

        if task.task_id != plan.task_id:
            raise ValueError("Task ID must match the plan task ID.")

        if task.status is not TaskStatus.PENDING:
            raise ValueError(
                "Only pending tasks can be executed."
            )

        route = self._task_router.route(plan)

        if route.agent_id is None:
            return TaskExecutionResult(
                task_id=task.task_id,
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
            )

        agent = self._agent_registry.get(route.agent_id)

        if agent is None:
            return TaskExecutionResult(
                task_id=task.task_id,
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
            )

        task.start()

        try:
            output = agent.run(task.description)

            if not isinstance(output, str) or not output.strip():
                raise ValueError(
                    "Agent returned an empty or non-string result."
                )

        except Exception as exc:
            error = str(exc).strip() or type(exc).__name__
            task.fail(error)

            return TaskExecutionResult(
                task_id=task.task_id,
                agent_id=route.agent_id,
                status=TaskExecutionStatus.FAILED,
                error=error,
            )

        task.complete(output)

        return TaskExecutionResult(
            task_id=task.task_id,
            agent_id=route.agent_id,
            status=TaskExecutionStatus.COMPLETED,
            result=task.result,
        )
