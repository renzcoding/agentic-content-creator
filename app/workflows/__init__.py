"""Expose workflow models and orchestration components."""

from app.workflows.execution_attempt import ExecutionAttempt
from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.stage_execution_record import StageExecutionRecord
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_execution import WorkflowExecution
from app.workflows.workflow_execution_observer import (
    WorkflowExecutionObserver,
)
from app.workflows.workflow_lifecycle_manager import WorkflowLifecycleManager
from app.workflows.workflow_lifecycle_manager_factory import (
    WorkflowLifecycleManagerFactory,
)
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.workflow_result import WorkflowResult
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_stage_outcome import WorkflowStageOutcome
from app.workflows.workflow_stage_result import WorkflowStageResult
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)

__all__ = [
    "ContentWorkflowStageHandler",
    "BaseWorkflowExecutionRepository",
    "SQLiteWorkflowExecutionRepository",
    "ExecutionAttempt",
    "StageExecutionRecord",
    "WorkflowContext",
    "WorkflowExecution",
    "WorkflowExecutionObserver",
    "WorkflowLifecycleManager",
    "WorkflowLifecycleManagerFactory",
    "TaskBackedWorkflowStageHandler",
    "WorkflowOrchestrator",
    "WorkflowResult",
    "WorkflowStageHandler",
    "WorkflowStageOutcome",
    "WorkflowStageResult",
    "WorkflowStageStatus",
    "WorkflowStatus",
    "WorkflowStatusTransitionPolicy",
]


def __getattr__(name: str):
    """Load application-dependent workflow components lazily."""
    if name == "ContentWorkflowStageHandler":
        from app.workflows.content_workflow_stage_handler import (
            ContentWorkflowStageHandler,
        )

        return ContentWorkflowStageHandler

    if name == "TaskBackedWorkflowStageHandler":
        from app.workflows.task_backed_workflow_stage_handler import (
            TaskBackedWorkflowStageHandler,
        )

        return TaskBackedWorkflowStageHandler

    raise AttributeError(
        f"module {__name__!r} has no attribute {name!r}"
    )
