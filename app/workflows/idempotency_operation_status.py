"""Define durable idempotency operation states."""

from enum import Enum


class IdempotencyOperationStatus(Enum):
    """Represent the lifecycle state of an idempotent operation."""

    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
