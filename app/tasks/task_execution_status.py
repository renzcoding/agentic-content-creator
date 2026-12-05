"""Define task execution outcome statuses."""

from enum import Enum


class TaskExecutionStatus(str, Enum):
    """Represent the outcome of a task execution attempt."""

    NOT_ROUTED = "not_routed"
    COMPLETED = "completed"
    FAILED = "failed"
