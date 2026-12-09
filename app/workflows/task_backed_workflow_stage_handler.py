"""Adapt registered task execution to the workflow stage contract."""

from app.application.task_application_service import TaskApplicationService
from app.tasks.task_execution_status import TaskExecutionStatus
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_stage_outcome import WorkflowStageOutcome
from app.workflows.workflow_stage_status import WorkflowStageStatus


class TaskBackedWorkflowStageHandler(WorkflowStageHandler):
    """Plan and execute a registered task through the application service."""

    def __init__(
        self,
        task_application_service: TaskApplicationService,
    ) -> None:
        """Initialize the handler with its application boundary."""
        if not isinstance(task_application_service, TaskApplicationService):
            raise TypeError(
                "Task application service must be a TaskApplicationService."
            )

        self._task_application_service = task_application_service

    @property
    def stage_name(self) -> str:
        """Return the workflow stage identifier."""
        return "task_execution"

    def execute(
        self,
        context: WorkflowContext,
    ) -> WorkflowStageOutcome:
        """Plan and execute the task described by the workflow context."""
        if not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        if "task_id" not in context.inputs:
            raise KeyError("Workflow context input 'task_id' is required.")

        if "required_capability_ids" not in context.inputs:
            raise KeyError(
                "Workflow context input 'required_capability_ids' is required."
            )

        task_id = context.inputs["task_id"]
        required_capability_ids = context.inputs["required_capability_ids"]

        plan = self._task_application_service.plan_task(
            task_id=task_id,
            required_capability_ids=required_capability_ids,
        )
        context.artifacts["task_plan"] = plan

        result = self._task_application_service.execute_task(
            task_id=task_id,
            plan=plan,
        )
        context.artifacts["task_execution_result"] = result

        if result.status is TaskExecutionStatus.COMPLETED:
            return WorkflowStageOutcome(
                status=WorkflowStageStatus.COMPLETED,
                output=result.result,
            )

        if result.status is TaskExecutionStatus.FAILED:
            return WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error=result.error,
            )

        if result.status is TaskExecutionStatus.NOT_ROUTED:
            return WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error=(
                    f"Task '{task_id}' could not be routed to an eligible Agent."
                ),
            )

        raise ValueError(
            f"Unsupported task execution status: {result.status!r}."
        )
