"""Define workflow stage lifecycle statuses."""

from enum import Enum


class WorkflowStageStatus(str, Enum):
    """Represent the lifecycle status of a workflow stage."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
