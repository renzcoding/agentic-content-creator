"""Provide immutable task routing result models."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskRoute:
    """Represent the Agent routing decision for a business task."""

    task_id: str
    agent_id: str | None

    def __post_init__(self) -> None:
        """Validate routing result data."""
        if not isinstance(self.task_id, str):
            raise TypeError("Task ID must be a string.")

        if not self.task_id.strip():
            raise ValueError("Task ID must not be empty.")

        if self.agent_id is not None:
            if not isinstance(self.agent_id, str):
                raise TypeError("Agent ID must be a string or None.")

            if not self.agent_id.strip():
                raise ValueError("Agent ID must not be empty.")

    @property
    def is_routed(self) -> bool:
        """Return whether an Agent was selected."""
        return self.agent_id is not None
