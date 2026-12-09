"""Provide mutable execution context for workflow stages."""

from copy import deepcopy
from dataclasses import dataclass, field
from uuid import UUID, uuid4


@dataclass
class WorkflowContext:
    """Share inputs, artifacts, and metadata across workflow stages."""

    workflow_id: str = field(default_factory=lambda: str(uuid4()))
    inputs: dict[str, object] = field(default_factory=dict)
    artifacts: dict[str, object] = field(default_factory=dict)
    metadata: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate and isolate context data after initialization."""
        if not isinstance(self.workflow_id, str):
            raise TypeError("Workflow ID must be a string.")

        try:
            parsed_id = UUID(self.workflow_id)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Workflow ID must be a valid UUID v4.") from None

        if parsed_id.version != 4:
            raise ValueError("Workflow ID must be a valid UUID v4.")

        self.workflow_id = str(parsed_id)
        self.inputs = self._copy_mapping(self.inputs, "Inputs")
        self.artifacts = self._copy_mapping(
            self.artifacts,
            "Artifacts",
        )
        self.metadata = self._copy_mapping(
            self.metadata,
            "Metadata",
        )

    @staticmethod
    def _copy_mapping(
        value: dict[str, object],
        label: str,
    ) -> dict[str, object]:
        """Validate and deeply copy a context mapping."""
        if not isinstance(value, dict):
            raise TypeError(f"{label} must be a dictionary.")

        for key in value:
            if not isinstance(key, str):
                raise TypeError(f"{label} keys must be strings.")

            if not key.strip():
                raise ValueError(f"{label} keys must not be empty.")

        return deepcopy(value)
