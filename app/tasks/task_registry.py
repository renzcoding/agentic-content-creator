"""Provide centralized BusinessTask registration."""

from app.tasks.business_task import BusinessTask


class TaskRegistry:
    """Register, retrieve, and remove BusinessTask entities."""

    def __init__(self) -> None:
        """Initialize an empty Task registry."""
        self._tasks: dict[str, BusinessTask] = {}

    def register(self, task: BusinessTask) -> None:
        """Register a BusinessTask by its permanent identifier."""
        if not isinstance(task, BusinessTask):
            raise TypeError("Only BusinessTask instances can be registered.")

        task_id = task.task_id

        if task_id in self._tasks:
            raise ValueError(
                f"Task ID '{task_id}' is already registered."
            )

        self._tasks[task_id] = task

    @staticmethod
    def _validate_task_id(task_id: str) -> str:
        """Validate and normalize a task identifier."""
        if not isinstance(task_id, str):
            raise TypeError("Task ID must be a string.")

        normalized_id = task_id.strip()
        if not normalized_id:
            raise ValueError("Task ID must not be empty.")

        return normalized_id

    def get(self, task_id: str) -> BusinessTask | None:
        """Retrieve a task by its permanent identifier."""
        normalized_id = self._validate_task_id(task_id)
        return self._tasks.get(normalized_id)

    def unregister(self, task_id: str) -> BusinessTask | None:
        """Remove and return a task by its permanent identifier."""
        normalized_id = self._validate_task_id(task_id)
        return self._tasks.pop(normalized_id, None)

    def list_tasks(self) -> list[BusinessTask]:
        """Return registered tasks in insertion order."""
        return list(self._tasks.values())
