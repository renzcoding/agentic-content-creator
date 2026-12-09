"""Define workflow lifecycle statuses."""

from enum import Enum


class WorkflowStatus(str, Enum):
    """Represent the lifecycle status of a workflow."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_HUMAN_REVIEW = "needs_human_review"
