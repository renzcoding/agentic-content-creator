"""Coordinate workflow execution with persistence."""

from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.workflow_result import WorkflowResult

from app.application.observability.workflow_execution_observability_observer import (
    WorkflowExecutionObservabilityObserver,
)
from app.application.observability.workflow_execution_observer_composite import (
    WorkflowExecutionObserverComposite,
)
from app.application.ports.workflow_observability_logger import (
    WorkflowObservabilityLogger,
)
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
        observability_logger: WorkflowObservabilityLogger | None = None,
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

        if observability_logger is not None and not isinstance(
            observability_logger,
            WorkflowObservabilityLogger,
        ):
            raise TypeError(
                "Observability logger must implement "
                "WorkflowObservabilityLogger or be None."
            )

        self._workflow_orchestrator = workflow_orchestrator
        self._workflow_execution_repository = workflow_execution_repository
        self._maintenance_coordinator = maintenance_coordinator
        self._observability_logger = observability_logger

    def execute(
        self,
        context: WorkflowContext | None = None,
    ) -> WorkflowResult:
        """Execute one workflow with an isolated persistence observer."""
        if context is None:
            context = WorkflowContext()
        elif not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext or None.")

        persistence_observer = WorkflowExecutionPersistenceObserver(
            context=context,
            repository=self._workflow_execution_repository,
        )
        observer = persistence_observer

        if self._observability_logger is not None:
            telemetry_observer = WorkflowExecutionObservabilityObserver(
                logger=self._observability_logger,
            )
            observer = WorkflowExecutionObserverComposite(
                persistence_observer=persistence_observer,
                telemetry_observer=telemetry_observer,
                logger=self._observability_logger,
            )

        with self._maintenance_coordinator.workflow_execution():
            return self._workflow_orchestrator.execute(
                context=context,
                observer=observer,
            )
