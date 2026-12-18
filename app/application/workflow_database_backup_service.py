"""Coordinate workflow database backup operations."""

from app.application.ports.workflow_database_backup_port import (
    WorkflowDatabaseBackupPort,
)
from app.application.workflow_database_backup_result import (
    WorkflowDatabaseBackupResult,
)
from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)


class WorkflowDatabaseBackupService:
    """Orchestrate backup operations and exclusive database maintenance."""

    def __init__(
        self,
        backup_port: WorkflowDatabaseBackupPort,
        maintenance_coordinator: WorkflowMaintenanceCoordinator,
    ) -> None:
        """Initialize the service with shared application dependencies."""
        if not isinstance(backup_port, WorkflowDatabaseBackupPort):
            raise TypeError(
                "Backup port must implement WorkflowDatabaseBackupPort."
            )

        if not isinstance(
            maintenance_coordinator,
            WorkflowMaintenanceCoordinator,
        ):
            raise TypeError(
                "Maintenance coordinator must be a "
                "WorkflowMaintenanceCoordinator."
            )

        self._backup_port = backup_port
        self._maintenance_coordinator = maintenance_coordinator

    def backup(self) -> WorkflowDatabaseBackupResult:
        """Create a consistent backup through the infrastructure port."""
        try:
            return self._backup_port.backup()
        except Exception as error:
            return self._failed_result("backup", error)

    def validate(
        self,
        artifact_path: str,
    ) -> WorkflowDatabaseBackupResult:
        """Validate a published backup artifact."""
        try:
            if not isinstance(artifact_path, str) or not artifact_path.strip():
                raise ValueError("Artifact path must be a non-empty string.")

            return self._backup_port.validate(artifact_path)
        except Exception as error:
            return self._failed_result("validate", error, artifact_path)

    def restore(
        self,
        artifact_path: str,
        *,
        confirmed: bool,
        maintenance_timeout: float | None = None,
    ) -> WorkflowDatabaseBackupResult:
        """Restore only after explicit approval and exclusive maintenance."""
        if confirmed is not True:
            return self._failed_result(
                "restore",
                "Explicit operator confirmation is required.",
                artifact_path,
            )

        if not isinstance(artifact_path, str) or not artifact_path.strip():
            return self._failed_result(
                "restore",
                "Artifact path must be a non-empty string.",
                (
                    artifact_path
                    if isinstance(artifact_path, str) and artifact_path.strip()
                    else None
                ),
            )

        try:
            with self._maintenance_coordinator.acquire_maintenance(
                timeout=maintenance_timeout,
            ) as authorization:
                validation = self._backup_port.validate(artifact_path)

                if not isinstance(validation, WorkflowDatabaseBackupResult):
                    raise TypeError(
                        "Backup validation returned an invalid result."
                    )

                if validation.status is not WorkflowDatabaseBackupStatus.COMPLETED:
                    return self._failed_result(
                        "restore",
                        f"Backup validation failed: {validation.error}",
                        artifact_path,
                    )

                return self._backup_port.restore(
                    artifact_path,
                    authorization,
                )

        except Exception as error:
            return self._failed_result("restore", error, artifact_path)

    @staticmethod
    def _failed_result(
        operation: str,
        error: Exception | str,
        artifact_path: str | None = None,
    ) -> WorkflowDatabaseBackupResult:
        """Create a normalized failed operation result."""
        return WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation=operation,
            artifact_path=artifact_path,
            error=str(error) or type(error).__name__,
        )
