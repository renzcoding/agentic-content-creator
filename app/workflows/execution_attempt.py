"""Provide the immutable identity and state of one workflow execution attempt."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from app.workflows.workflow_status import WorkflowStatus


@dataclass(frozen=True)
class ExecutionAttempt:
    """Represent one execution attempt belonging to a logical workflow."""

    workflow_id: str
    attempt_number: int
    status: WorkflowStatus
    started_at: datetime
    execution_id: str | None = None
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate and normalize execution attempt fields."""
        if self.execution_id is None:
            execution_id = str(uuid4())
        else:
            execution_id = self._validate_uuid(
                self.execution_id,
                "Execution ID",
            )

        workflow_id = self._validate_uuid(
            self.workflow_id,
            "Workflow ID",
        )

        if (
            not isinstance(self.attempt_number, int)
            or isinstance(self.attempt_number, bool)
        ):
            raise TypeError("Attempt number must be an integer.")

        if self.attempt_number <= 0:
            raise ValueError("Attempt number must be positive.")

        if not isinstance(self.status, WorkflowStatus):
            raise TypeError("Status must be a WorkflowStatus value.")

        if not isinstance(self.started_at, datetime):
            raise TypeError("Started at must be a datetime.")

        if (
            self.started_at.tzinfo is None
            or self.started_at.utcoffset() is None
        ):
            raise ValueError("Started at must be timezone-aware.")

        if self.finished_at is not None:
            if not isinstance(self.finished_at, datetime):
                raise TypeError("Finished at must be a datetime or None.")

            if (
                self.finished_at.tzinfo is None
                or self.finished_at.utcoffset() is None
            ):
                raise ValueError("Finished at must be timezone-aware.")

            if self.finished_at < self.started_at:
                raise ValueError(
                    "Finished at cannot be earlier than started at."
                )

        normalized_error = self.error

        if normalized_error is not None:
            if not isinstance(normalized_error, str):
                raise TypeError("Error must be a string or None.")

            normalized_error = normalized_error.strip()

            if not normalized_error:
                raise ValueError("Error must not be empty.")

        if self.status is WorkflowStatus.FAILED:
            if normalized_error is None:
                raise ValueError("A failed execution attempt must contain an error.")
        elif normalized_error is not None:
            raise ValueError("Only a failed execution attempt may contain an error.")

        object.__setattr__(self, "execution_id", execution_id)
        object.__setattr__(self, "workflow_id", workflow_id)
        object.__setattr__(self, "error", normalized_error)

    @staticmethod
    def _validate_uuid(value: str, label: str) -> str:
        """Validate and normalize a UUID v4 identifier."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} must be a valid UUID v4.")

        try:
            parsed_uuid = UUID(value)
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError(f"{label} must be a valid UUID v4.") from exc

        if parsed_uuid.version != 4:
            raise ValueError(f"{label} must be a valid UUID v4.")

        return str(parsed_uuid)
