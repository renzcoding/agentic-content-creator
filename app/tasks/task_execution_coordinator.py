"""Coordinate business task routing and idempotent Agent execution."""

from datetime import datetime, timezone

from app.core.agent_registry import AgentRegistry
from app.tasks.business_task import BusinessTask
from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_execution_status import TaskExecutionStatus
from app.tasks.task_plan import TaskPlan
from app.tasks.task_registry import TaskRegistry
from app.tasks.task_router import TaskRouter
from app.tasks.task_status import TaskStatus
from app.workflows.base_idempotency_repository import (
    BaseIdempotencyRepository,
)
from app.workflows.idempotency_claim_status import IdempotencyClaimStatus
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)
from app.workflows.idempotency_request_fingerprint import (
    create_request_fingerprint,
)


class TaskExecutionCoordinator:
    """Coordinate task lifecycle and protected synchronous Agent execution."""

    IDEMPOTENCY_SCOPE = "task_execution"
    IDEMPOTENCY_OPERATION_TYPE = "agent_execution"

    def __init__(
        self,
        task_router: TaskRouter,
        agent_registry: AgentRegistry,
        task_registry: TaskRegistry | None = None,
        *,
        idempotency_repository: BaseIdempotencyRepository,
    ) -> None:
        """Initialize the coordinator with mandatory idempotency protection."""
        if not isinstance(task_router, TaskRouter):
            raise TypeError("Task router must be a TaskRouter instance.")

        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("Agent registry must be an AgentRegistry instance.")

        if task_registry is not None and not isinstance(
            task_registry,
            TaskRegistry,
        ):
            raise TypeError("Task registry must be a TaskRegistry instance.")

        if not isinstance(
            idempotency_repository,
            BaseIdempotencyRepository,
        ):
            raise TypeError(
                "Idempotency repository must implement "
                "BaseIdempotencyRepository."
            )

        self._task_router = task_router
        self._agent_registry = agent_registry
        self._task_registry = task_registry
        self._idempotency_repository = idempotency_repository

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
            raise LookupError(f"Task '{task_id}' is not registered.")

        return self.execute(task, plan)

    def _create_request_fingerprint(
        self,
        task: BusinessTask,
        plan: TaskPlan,
    ) -> str:
        """Fingerprint the complete logical task execution request."""
        request = {
            "task_id": task.task_id,
            "description": task.description,
            "priority": task.priority,
            "required_capability_ids": list(
                plan.required_capability_ids
            ),
            "candidates": [
                {
                    "agent_id": candidate.agent_id,
                    "matched_capability_ids": list(
                        candidate.matched_capability_ids
                    ),
                }
                for candidate in plan.candidates
            ],
        }
        return create_request_fingerprint(request)

    def _finalize_operation(
        self,
        operation: IdempotencyOperation,
        *,
        status: IdempotencyOperationStatus,
        error: str | None = None,
        result_payload: dict | None = None,
    ) -> None:
        """Persist the outcome without performing any external side effect."""
        finalized = IdempotencyOperation(
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=status,
            created_at=operation.created_at,
            updated_at=datetime.now(timezone.utc),
            result_payload=result_payload,
            error=error,
            operation_id=operation.operation_id,
        )
        self._idempotency_repository.finalize_operation(finalized)

    def execute(
        self,
        task: BusinessTask,
        plan: TaskPlan,
    ) -> TaskExecutionResult:
        """Route and execute a pending task only after an atomic idempotency claim."""
        if not isinstance(task, BusinessTask):
            raise TypeError("Task must be a BusinessTask instance.")

        if not isinstance(plan, TaskPlan):
            raise TypeError("Plan must be a TaskPlan instance.")

        if task.task_id != plan.task_id:
            raise ValueError("Task ID must match the plan task ID.")

        if task.status is not TaskStatus.PENDING:
            raise ValueError("Only pending tasks can be executed.")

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

        now = datetime.now(timezone.utc)
        operation = IdempotencyOperation(
            scope=self.IDEMPOTENCY_SCOPE,
            operation_type=self.IDEMPOTENCY_OPERATION_TYPE,
            idempotency_key=task.task_id,
            request_fingerprint=self._create_request_fingerprint(
                task,
                plan,
            ),
            status=IdempotencyOperationStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
        claim = self._idempotency_repository.claim_operation(operation)

        if claim.status is not IdempotencyClaimStatus.CLAIMED:
            if claim.status is IdempotencyClaimStatus.EXISTING:
                error = (
                    "Task execution is blocked because an idempotency "
                    f"operation already exists with status "
                    f"'{claim.operation.status.value}'."
                )
            else:
                error = (
                    "Task execution is blocked because the idempotency key "
                    "was previously claimed with a different request."
                )

            return TaskExecutionResult(
                task_id=task.task_id,
                agent_id=route.agent_id,
                status=TaskExecutionStatus.FAILED,
                error=error,
            )

        task.start()

        try:
            output = agent.run(task.description)

            if not isinstance(output, str) or not output.strip():
                raise ValueError(
                    "Agent returned an empty or non-string result."
                )

            normalized_output = output.strip()

        except Exception as exc:
            error = str(exc).strip() or type(exc).__name__
            self._finalize_operation(
                claim.operation,
                status=IdempotencyOperationStatus.UNKNOWN,
                error=error,
            )
            task.fail(error)

            return TaskExecutionResult(
                task_id=task.task_id,
                agent_id=route.agent_id,
                status=TaskExecutionStatus.FAILED,
                error=error,
            )

        self._finalize_operation(
            claim.operation,
            status=IdempotencyOperationStatus.SUCCEEDED,
            result_payload={"result": normalized_output},
        )
        task.complete(normalized_output)

        return TaskExecutionResult(
            task_id=task.task_id,
            agent_id=route.agent_id,
            status=TaskExecutionStatus.COMPLETED,
            result=task.result,
        )
