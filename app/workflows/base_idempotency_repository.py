"""Define the durable idempotency repository contract."""

from abc import ABC, abstractmethod

from app.workflows.idempotency_claim_result import IdempotencyClaimResult
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)


class BaseIdempotencyRepository(ABC):
    """Abstract contract for idempotency operation persistence."""

    @abstractmethod
    def claim_operation(
        self,
        operation: IdempotencyOperation,
    ) -> IdempotencyClaimResult:
        """Atomically claim a logical operation or return its existing record."""
        raise NotImplementedError

    @abstractmethod
    def get_operation(
        self,
        scope: str,
        operation_type: str,
        idempotency_key: str,
    ) -> IdempotencyOperation | None:
        """Retrieve an operation by its logical identity."""
        raise NotImplementedError

    @abstractmethod
    def get_operation_by_id(
        self,
        operation_id: str,
    ) -> IdempotencyOperation | None:
        """Retrieve an operation by its durable identifier."""
        raise NotImplementedError

    @abstractmethod
    def finalize_operation(
        self,
        operation: IdempotencyOperation,
    ) -> None:
        """Persist a validated PENDING operation outcome."""
        raise NotImplementedError

    @abstractmethod
    def reconcile_operation(
        self,
        operation_id: str,
        outcome: IdempotencyOperationStatus,
        error: str | None = None,
        result_payload: dict | None = None,
    ) -> IdempotencyOperation:
        """Explicitly resolve an UNKNOWN operation without re-execution."""
        raise NotImplementedError

    @abstractmethod
    def list_operations(
        self,
        scope: str | None = None,
        operation_type: str | None = None,
    ) -> list[IdempotencyOperation]:
        """List operations in deterministic order."""
        raise NotImplementedError
