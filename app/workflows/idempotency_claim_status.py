"""Define idempotency claim outcomes."""

from enum import Enum


class IdempotencyClaimStatus(Enum):
    """Represent whether a logical operation was newly claimed."""

    CLAIMED = "CLAIMED"
    EXISTING = "EXISTING"
    CONFLICT = "CONFLICT"
