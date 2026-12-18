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
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)


class WorkflowExecutionPersistenceService:
    """Execute workflows while persisting their lifecycle events."""

    def __init__(
        self,
        workflow_orchestrator: WorkflowOrchestrator,
        workflow_execution_repository: BaseWorkflowExecutionRepository,
        maintenance_coordinator: WorkflowMaintenanceCoordinator | None = None,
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

        if maintenance_coordinator is None:
            maintenance_coordinator = WorkflowMaintenanceCoordinator()
        elif not isinstance(
            maintenance_coordinator,
            WorkflowMaintenanceCoordinator,
        ):
            raise TypeError(
                "Maintenance coordinator must be a "
                "WorkflowMaintenanceCoordinator or None."
            )

        self._workflow_orchestrator = workflow_orchestrator
        self._workflow_execution_repository = workflow_execution_repository
        self._maintenance_coordinator = maintenance_coordinator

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
        with self._maintenance_coordinator.workflow_execution():
            return self._workflow_orchestrator.execute(
                context=context,
                observer=observer,
            )
