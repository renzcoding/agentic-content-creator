"""Provide immutable task execution result models."""

from dataclasses import dataclass

from app.tasks.task_execution_status import TaskExecutionStatus


@dataclass(frozen=True)
class TaskExecutionResult:
    """Represent the outcome of a task execution attempt."""

    task_id: str
    agent_id: str | None
    status: TaskExecutionStatus
    result: str | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate execution result data."""
        if not isinstance(self.task_id, str):
            raise TypeError("Task ID must be a string.")

        if not self.task_id.strip():
            raise ValueError("Task ID must not be empty.")

        if self.agent_id is not None:
            if not isinstance(self.agent_id, str):
                raise TypeError("Agent ID must be a string or None.")

            if not self.agent_id.strip():
                raise ValueError("Agent ID must not be empty.")

        if not isinstance(self.status, TaskExecutionStatus):
            raise TypeError(
                "Status must be a TaskExecutionStatus."
            )

        self._validate_optional_text(self.result, "Result")
        self._validate_optional_text(self.error, "Error")

        if self.status is TaskExecutionStatus.NOT_ROUTED:
            if self.agent_id is not None:
                raise ValueError(
                    "A not-routed result must not have an Agent ID."
                )

            if self.result is not None or self.error is not None:
                raise ValueError(
                    "A not-routed result must not contain result or error."
                )

        elif self.status is TaskExecutionStatus.COMPLETED:
            if self.agent_id is None:
                raise ValueError(
                    "A completed result must have an Agent ID."
                )

            if self.result is None:
                raise ValueError(
                    "A completed result must contain a result."
                )

            if self.error is not None:
                raise ValueError(
                    "A completed result must not contain an error."
                )

        elif self.status is TaskExecutionStatus.FAILED:
            if self.agent_id is None:
                raise ValueError(
                    "A failed result must have an Agent ID."
                )

            if self.error is None:
                raise ValueError(
                    "A failed result must contain an error."
                )

            if self.result is not None:
                raise ValueError(
                    "A failed result must not contain a result."
                )

    @staticmethod
    def _validate_optional_text(
        value: str | None,
        label: str,
    ) -> None:
        """Validate optional non-empty text values."""
        if value is None:
            return

        if not isinstance(value, str):
            raise TypeError(f"{label} must be a string or None.")

        if not value.strip():
            raise ValueError(f"{label} must not be empty.")

    @property
    def is_routed(self) -> bool:
        """Return whether an Agent was selected."""
        return self.agent_id is not None

    @property
    def is_successful(self) -> bool:
        """Return whether task execution completed successfully."""
        return self.status is TaskExecutionStatus.COMPLETED
