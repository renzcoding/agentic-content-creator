"""Coordinate workflow execution with persistence."""

from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.workflow_result import WorkflowResult

from app.application.workflow_execution_persistence_observer import (
    WorkflowExecutionPersistenceObserver,
)


class WorkflowExecutionPersistenceService:
    """Execute workflows while persisting their lifecycle events."""

    def __init__(
        self,
        workflow_orchestrator: WorkflowOrchestrator,
        workflow_execution_repository: BaseWorkflowExecutionRepository,
    ) -> None:
        """Initialize the service with replaceable workflow dependencies."""
        if not isinstance(workflow_orchestrator, WorkflowOrchestrator):
            raise TypeError(
                "Workflow orchestrator must be a WorkflowOrchestrator."
            )

        if not isinstance(
            workflow_execution_repository,
            BaseWorkflowExecutionRepository,
        ):
            raise TypeError(
                "Workflow execution repository must implement "
                "BaseWorkflowExecutionRepository."
            )

        self._workflow_orchestrator = workflow_orchestrator
        self._workflow_execution_repository = workflow_execution_repository

    def execute(
        self,
        context: WorkflowContext | None = None,
    ) -> WorkflowResult:
        """Execute one workflow with an isolated persistence observer."""
        if context is None:
            context = WorkflowContext()
        elif not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext or None.")

        observer = WorkflowExecutionPersistenceObserver(
            context=context,
            repository=self._workflow_execution_repository,
        )
        return self._workflow_orchestrator.execute(
            context=context,
            observer=observer,
        )
