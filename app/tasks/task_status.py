"""Define BusinessTask lifecycle statuses."""

from enum import Enum


class TaskStatus(str, Enum):
    """Represent the lifecycle state of a business task."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
