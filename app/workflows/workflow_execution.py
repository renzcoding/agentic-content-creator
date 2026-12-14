"""Represent the persisted identity and state of a logical workflow."""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from app.workflows.workflow_status import WorkflowStatus

@dataclass
class WorkflowExecution:
    """Represent one logical workflow execution."""

    workflow_id: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    updated_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate and isolate workflow execution data."""
        if not isinstance(self.workflow_id, str):
            raise TypeError("Workflow ID must be a string.")

        try:
            parsed_id = UUID(self.workflow_id)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Workflow ID must be a valid UUID v4.") from None

        if parsed_id.version != 4:
            raise ValueError("Workflow ID must be a valid UUID v4.")

        if not isinstance(self.status, WorkflowStatus):
            raise TypeError("Status must be a WorkflowStatus value.")

        self._validate_timestamp(self.created_at, "Created at")
        self._validate_timestamp(self.updated_at, "Updated at")

        if self.updated_at < self.created_at:
            raise ValueError(
                "Updated at cannot be earlier than created at."
            )

        self.workflow_id = str(parsed_id)
        self.metadata = self._copy_metadata(self.metadata)

    @staticmethod
    def _validate_timestamp(value: datetime, label: str) -> None:
        """Require a timezone-aware datetime."""
        if not isinstance(value, datetime):
            raise TypeError(f"{label} must be a datetime.")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{label} must be timezone-aware.")

    @staticmethod
    def _copy_metadata(value: dict[str, object]) -> dict[str, object]:
        """Validate and deeply copy workflow metadata."""
        if not isinstance(value, dict):
            raise TypeError("Metadata must be a dictionary.")

        for key in value:
            if not isinstance(key, str):
                raise TypeError("Metadata keys must be strings.")

            if not key.strip():
                raise ValueError("Metadata keys must not be empty.")

        return deepcopy(value)
