"""Coordinate workflow database backup operations and observability."""

import time
from datetime import datetime, timezone
from typing import Callable

from app.application.ports.workflow_database_backup_port import (
    WorkflowDatabaseBackupPort,
)
from app.application.ports.workflow_observability_logger import (
    WorkflowObservabilityLogger,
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
        observability_logger: WorkflowObservabilityLogger | None = None,
        monotonic_clock: Callable[[], float] = time.monotonic,
        utc_clock: Callable[[], datetime] | None = None,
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

        if observability_logger is not None and not isinstance(
            observability_logger,
            WorkflowObservabilityLogger,
        ):
            raise TypeError(
                "Observability logger must implement "
                "WorkflowObservabilityLogger or be None."
            )

        if not callable(monotonic_clock):
            raise TypeError("Monotonic clock must be callable.")

        if utc_clock is not None and not callable(utc_clock):
            raise TypeError("UTC clock must be callable or None.")

        self._backup_port = backup_port
        self._maintenance_coordinator = maintenance_coordinator
        self._observability_logger = observability_logger
        self._monotonic_clock = monotonic_clock
        self._utc_clock = utc_clock or (
            lambda: datetime.now(timezone.utc)
        )

    def backup(self) -> WorkflowDatabaseBackupResult:
        """Create a consistent backup through the infrastructure port."""
        return self._observe(
            "backup",
            self._backup,
        )

    def validate(
        self,
        artifact_path: str,
    ) -> WorkflowDatabaseBackupResult:
        """Validate a published backup artifact."""
        return self._observe(
            "validate",
            lambda: self._validate(artifact_path),
        )

    def restore(
        self,
        artifact_path: str,
        *,
        confirmed: bool,
        maintenance_timeout: float | None = None,
    ) -> WorkflowDatabaseBackupResult:
        """Restore only after explicit approval and exclusive maintenance."""
        return self._observe(
            "restore",
            lambda: self._restore(
                artifact_path,
                confirmed=confirmed,
                maintenance_timeout=maintenance_timeout,
            ),
        )

    def _backup(self) -> WorkflowDatabaseBackupResult:
        try:
            return self._backup_port.backup()
        except Exception as error:
            return self._failed_result("backup", error)

    def _validate(
        self,
        artifact_path: str,
    ) -> WorkflowDatabaseBackupResult:
        try:
            if not isinstance(artifact_path, str) or not artifact_path.strip():
                raise ValueError("Artifact path must be a non-empty string.")

            return self._backup_port.validate(artifact_path)
        except Exception as error:
            return self._failed_result("validate", error, artifact_path)

    def _restore(
        self,
        artifact_path: str,
        *,
        confirmed: bool,
        maintenance_timeout: float | None,
    ) -> WorkflowDatabaseBackupResult:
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
                None,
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

    def _observe(
        self,
        operation: str,
        callback: Callable[[], WorkflowDatabaseBackupResult],
    ) -> WorkflowDatabaseBackupResult:
        """Emit isolated start and terminal telemetry around one operation."""
        started_at = self._safe_monotonic_time()
        start_fields: dict[str, object] = {
            "component": "workflow_database_backup",
            "operation": operation,
        }
        timestamp = self._safe_timestamp()
        if timestamp is not None:
            start_fields["timestamp"] = timestamp

        self._emit(
            f"workflow_database.{operation}.started",
            start_fields,
        )

        try:
            result = callback()
            if not isinstance(result, WorkflowDatabaseBackupResult):
                raise TypeError(
                    "Backup operation returned an invalid result."
                )
        except Exception as error:
            result = self._failed_result(operation, error)

        fields: dict[str, object] = {
            "component": "workflow_database_backup",
            "operation": operation,
            "status": result.status.value,
        }
        timestamp = self._safe_timestamp()
        duration = self._safe_duration_ms(started_at)

        if timestamp is not None:
            fields["timestamp"] = timestamp
        if duration is not None:
            fields["duration_ms"] = duration

        if result.status is WorkflowDatabaseBackupStatus.FAILED:
            fields["error_type"] = "OperationFailed"

        self._emit(
            f"workflow_database.{operation}.{result.status.value}",
            fields,
        )
        return result

    def _emit(
        self,
        event: str,
        fields: dict[str, object],
    ) -> None:
        """Prevent ordinary telemetry failures from changing operation flow."""
        if self._observability_logger is None:
            return

        try:
            self._observability_logger.log_event(event, fields)
        except Exception:
            pass

    def _safe_monotonic_time(self) -> float | None:
        """Read the monotonic clock without affecting business operations."""
        try:
            return self._monotonic_clock()
        except Exception:
            return None

    def _safe_timestamp(self) -> str | None:
        """Return a UTC timestamp, isolating clock and formatting failures."""
        try:
            value = self._utc_clock()
            if not isinstance(value, datetime):
                return None
            if value.tzinfo is None:
                return None
            return value.astimezone(timezone.utc).isoformat()
        except Exception:
            return None

    def _safe_duration_ms(
        self,
        started_at: float | None,
    ) -> float | None:
        """Return a monotonic duration without affecting business outcomes."""
        if started_at is None:
            return None

        try:
            elapsed = self._monotonic_clock() - started_at
            return round(max(0.0, elapsed * 1000), 3)
        except Exception:
            return None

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
