"""Represent the result of an atomic idempotency claim."""

from dataclasses import dataclass

from app.workflows.idempotency_claim_status import IdempotencyClaimStatus
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)


@dataclass(frozen=True)
class IdempotencyClaimResult:
    """Pair a claim outcome with its durable operation record."""

    status: IdempotencyClaimStatus
    operation: IdempotencyOperation

    def __post_init__(self) -> None:
        if not isinstance(self.status, IdempotencyClaimStatus):
            raise TypeError("status must be an IdempotencyClaimStatus.")

        if not isinstance(self.operation, IdempotencyOperation):
            raise TypeError("operation must be an IdempotencyOperation.")

        if (
            self.status is IdempotencyClaimStatus.CLAIMED
            and self.operation.status is not IdempotencyOperationStatus.PENDING
        ):
            raise ValueError("CLAIMED operations must be PENDING.")
