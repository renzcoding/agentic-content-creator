"""Define workflow database backup operation statuses."""

from enum import Enum


class WorkflowDatabaseBackupStatus(str, Enum):
    """Represent the outcome of a database backup operation."""

    COMPLETED = "completed"
    FAILED = "failed"
