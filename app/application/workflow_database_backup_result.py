"""Provide immutable workflow database backup operation results."""

from dataclasses import dataclass

from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)


@dataclass(frozen=True)
class WorkflowDatabaseBackupResult:
    """Represent the outcome of a backup, validation, or restore operation."""

    status: WorkflowDatabaseBackupStatus
    operation: str
    artifact_path: str | None = None
    error: str | None = None
    checksum: str | None = None

    def __post_init__(self) -> None:
        """Validate backup operation result data."""
        if not isinstance(self.status, WorkflowDatabaseBackupStatus):
            raise TypeError(
                "Status must be a WorkflowDatabaseBackupStatus."
            )

        if not isinstance(self.operation, str):
            raise TypeError("Operation must be a string.")

        normalized_operation = self.operation.strip().lower()
        if normalized_operation not in {"backup", "validate", "restore"}:
            raise ValueError("Operation must be backup, validate, or restore.")

        object.__setattr__(self, "operation", normalized_operation)

        object.__setattr__(
            self,
            "artifact_path",
            self._validate_optional_text(self.artifact_path, "Artifact path"),
        )
        object.__setattr__(
            self,
            "error",
            self._validate_optional_text(self.error, "Error"),
        )
        object.__setattr__(
            self,
            "checksum",
            self._validate_optional_text(self.checksum, "Checksum"),
        )

        if self.status is WorkflowDatabaseBackupStatus.COMPLETED:
            if self.error is not None:
                raise ValueError(
                    "A completed operation must not contain an error."
                )
        elif self.error is None:
            raise ValueError(
                "A failed operation must contain an error."
            )

        if self.checksum is not None:
            if len(self.checksum) != 64:
                raise ValueError("Checksum must be a SHA-256 hex digest.")

            try:
                int(self.checksum, 16)
            except ValueError:
                raise ValueError(
                    "Checksum must contain hexadecimal characters only."
                ) from None

            object.__setattr__(self, "checksum", self.checksum.lower())

    @staticmethod
    def _validate_optional_text(
        value: str | None,
        label: str,
    ) -> str | None:
        """Validate and normalize optional non-empty text values."""
        if value is None:
            return None

        if not isinstance(value, str):
            raise TypeError(f"{label} must be a string or None.")

        normalized_value = value.strip()
        if not normalized_value:
            raise ValueError(f"{label} must not be empty.")

        return normalized_value
