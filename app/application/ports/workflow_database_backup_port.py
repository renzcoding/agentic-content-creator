"""Define the workflow database backup infrastructure contract."""

from abc import ABC, abstractmethod

from app.application.workflow_database_backup_result import (
    WorkflowDatabaseBackupResult,
)
from app.application.ports.workflow_maintenance_authorization import (
    WorkflowMaintenanceAuthorization,
)


class WorkflowDatabaseBackupPort(ABC):
    """Abstract contract for workflow database backup operations."""

    @abstractmethod
    def backup(self) -> WorkflowDatabaseBackupResult:
        """Create and publish a consistent database backup."""
        raise NotImplementedError

    @abstractmethod
    def validate(
        self,
        artifact_path: str,
    ) -> WorkflowDatabaseBackupResult:
        """Validate a published backup artifact."""
        raise NotImplementedError

    @abstractmethod
    def restore(
        self,
        artifact_path: str,
        authorization: WorkflowMaintenanceAuthorization,
    ) -> WorkflowDatabaseBackupResult:
        """Restore only while exclusive maintenance authorization is active."""
        raise NotImplementedError
