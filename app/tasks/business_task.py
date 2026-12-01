"""Provide the BusinessTask entity."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.tasks.task_status import TaskStatus


class BusinessTask:
    """Represent an independently managed business task."""

    def __init__(
        self,
        description: str,
        priority: int = 3,
        task_id: str | None = None,
    ) -> None:
        """Initialize a task with a permanent UUID v4 identifier."""
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Task description must not be empty.")

        if (
            not isinstance(priority, int)
            or isinstance(priority, bool)
            or not 1 <= priority <= 5
        ):
            raise ValueError("Task priority must be an integer from 1 to 5.")

        if task_id is None:
            task_id = str(uuid4())

        task_id = self._validate_task_id(task_id)

        now = datetime.now(timezone.utc)

        self._task_id = task_id
        self._description = description.strip()
        self._priority = priority
        self._status = TaskStatus.PENDING
        self._result: str | None = None
        self._error: str | None = None
        self._created_at = now
        self._updated_at = now

    @staticmethod
    def _validate_task_id(task_id: str) -> str:
        """Validate and normalize a UUID v4 task identifier."""
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task ID must be a non-empty UUID string.")

        try:
            parsed_id = UUID(task_id)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Task ID must be a valid UUID v4.") from None

        if parsed_id.version != 4:
            raise ValueError("Task ID must be a valid UUID v4.")

        return str(parsed_id)

    @property
    def task_id(self) -> str:
        """Return the permanent task identifier."""
        return self._task_id

    @property
    def description(self) -> str:
        """Return the task description."""
        return self._description

    @property
    def priority(self) -> int:
        """Return the task priority."""
        return self._priority

    @property
    def status(self) -> TaskStatus:
        """Return the current task status."""
        return self._status

    @property
    def result(self) -> str | None:
        """Return the task result, if completed."""
        return self._result

    @property
    def error(self) -> str | None:
        """Return the task error, if failed."""
        return self._error

    @property
    def created_at(self) -> datetime:
        """Return the task creation timestamp."""
        return self._created_at

    @property
    def updated_at(self) -> datetime:
        """Return the latest task update timestamp."""
        return self._updated_at

    def start(self) -> None:
        """Transition a pending task to in progress."""
        self._require_status(TaskStatus.PENDING)
        self._transition_to(TaskStatus.IN_PROGRESS)

    def complete(self, result: str) -> None:
        """Complete an in-progress task with a result."""
        self._require_status(TaskStatus.IN_PROGRESS)

        if not isinstance(result, str) or not result.strip():
            raise ValueError("Task result must not be empty.")

        self._result = result.strip()
        self._transition_to(TaskStatus.COMPLETED)

    def fail(self, error: str) -> None:
        """Mark an in-progress task as failed."""
        self._require_status(TaskStatus.IN_PROGRESS)

        if not isinstance(error, str) or not error.strip():
            raise ValueError("Task error must not be empty.")

        self._error = error.strip()
        self._transition_to(TaskStatus.FAILED)

    def cancel(self) -> None:
        """Cancel a pending or in-progress task."""
        if self._status not in (
            TaskStatus.PENDING,
            TaskStatus.IN_PROGRESS,
        ):
            raise ValueError(
                f"Cannot cancel a task in '{self._status.value}' status."
            )

        self._transition_to(TaskStatus.CANCELLED)

    def _require_status(self, expected_status: TaskStatus) -> None:
        """Ensure a lifecycle operation is valid for the current status."""
        if self._status is not expected_status:
            raise ValueError(
                f"Expected task status '{expected_status.value}', "
                f"but found '{self._status.value}'."
            )

    def _transition_to(self, status: TaskStatus) -> None:
        """Update task status and timestamp."""
        self._status = status
        self._updated_at = datetime.now(timezone.utc)
