"""Expose application composition components."""

from app.application.content_workflow_service import ContentWorkflowService
from app.application.workflow_checkpoint_snapshot_builder import (
    WorkflowCheckpointSnapshotBuilder,
)
from app.application.workflow_database_backup_service import (
    WorkflowDatabaseBackupService,
)
from app.application.task_application_service import TaskApplicationService
from app.application.workflow_execution_persistence_service import (
    WorkflowExecutionPersistenceService,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)

__all__ = [
    "ApplicationContainer",
    "ContentWorkflowService",
    "WorkflowCheckpointSnapshotBuilder",
    "TaskApplicationService",
    "WorkflowExecutionPersistenceService",
    "WorkflowMaintenanceCoordinator",
    "WorkflowDatabaseBackupService",
    "create_application_container",
]


def __getattr__(name: str):
    """Load composition components only when they are requested."""
    if name in {"ApplicationContainer", "create_application_container"}:
        from app.application.application_container import (
            ApplicationContainer,
            create_application_container,
        )

        exports = {
            "ApplicationContainer": ApplicationContainer,
            "create_application_container": create_application_container,
        }
        return exports[name]

    raise AttributeError(
        f"module {__name__!r} has no attribute {name!r}"
    )
