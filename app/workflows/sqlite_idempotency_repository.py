"""SQLite persistence adapter for idempotency operations."""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from app.workflows.base_idempotency_repository import (
    BaseIdempotencyRepository,
)
from app.workflows.idempotency_claim_result import IdempotencyClaimResult
from app.workflows.idempotency_claim_status import IdempotencyClaimStatus
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)


class SQLiteIdempotencyRepository(BaseIdempotencyRepository):
    """Persist idempotency operations in a dedicated SQLite database."""

    def __init__(
        self,
        database_path: str = "outputs/idempotency_operations.db",
    ) -> None:
        """Initialize the dedicated idempotency database."""
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS idempotency_operations (
                    operation_id TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    operation_type TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_fingerprint TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('PENDING', 'SUCCEEDED', 'FAILED', 'UNKNOWN')
                    ),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result_payload_json TEXT,
                    error TEXT,
                    UNIQUE (scope, operation_type, idempotency_key)
                )
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection with a bounded lock wait."""
        with closing(
            sqlite3.connect(self.database_path, timeout=30)
        ) as connection:
            with connection:
                yield connection

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        return value.isoformat()

    @staticmethod
    def _deserialize_datetime(value: str) -> datetime:
        return datetime.fromisoformat(value)

    @staticmethod
    def _serialize_payload(payload: dict | None) -> str | None:
        if payload is None:
            return None
        return json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )

    @staticmethod
    def _deserialize_payload(value: str | None) -> dict | None:
        if value is None:
            return None
        payload = json.loads(value)
        if type(payload) is not dict:
            raise ValueError("Persisted result payload must be a JSON object.")
        return payload

    @classmethod
    def _operation_from_row(cls, row: tuple) -> IdempotencyOperation:
        return IdempotencyOperation(
            operation_id=row[0],
            scope=row[1],
            operation_type=row[2],
            idempotency_key=row[3],
            request_fingerprint=row[4],
            status=IdempotencyOperationStatus(row[5]),
            created_at=cls._deserialize_datetime(row[6]),
            updated_at=cls._deserialize_datetime(row[7]),
            result_payload=cls._deserialize_payload(row[8]),
            error=row[9],
        )

    @staticmethod
    def _select_columns() -> str:
        return """
            operation_id, scope, operation_type, idempotency_key,
            request_fingerprint, status, created_at, updated_at,
            result_payload_json, error
        """

    def claim_operation(
        self,
        operation: IdempotencyOperation,
    ) -> IdempotencyClaimResult:
        """Atomically insert a PENDING operation or identify its duplicate."""
        if not isinstance(operation, IdempotencyOperation):
            raise TypeError("operation must be an IdempotencyOperation.")

        if operation.status is not IdempotencyOperationStatus.PENDING:
            raise ValueError("Only PENDING operations can be claimed.")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            try:
                connection.execute(
                    """
                    INSERT INTO idempotency_operations (
                        operation_id, scope, operation_type,
                        idempotency_key, request_fingerprint, status,
                        created_at, updated_at, result_payload_json, error
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        operation.operation_id,
                        operation.scope,
                        operation.operation_type,
                        operation.idempotency_key,
                        operation.request_fingerprint,
                        operation.status.value,
                        self._serialize_datetime(operation.created_at),
                        self._serialize_datetime(operation.updated_at),
                        None,
                        None,
                    ),
                )
                return IdempotencyClaimResult(
                    IdempotencyClaimStatus.CLAIMED,
                    operation,
                )
            except sqlite3.IntegrityError:
                row = connection.execute(
                    f"""
                    SELECT {self._select_columns()}
                    FROM idempotency_operations
                    WHERE scope = ? AND operation_type = ?
                      AND idempotency_key = ?
                    """,
                    (
                        operation.scope,
                        operation.operation_type,
                        operation.idempotency_key,
                    ),
                ).fetchone()

                if row is None:
                    raise

                existing = self._operation_from_row(row)
                status = (
                    IdempotencyClaimStatus.EXISTING
                    if existing.request_fingerprint
                    == operation.request_fingerprint
                    else IdempotencyClaimStatus.CONFLICT
                )
                return IdempotencyClaimResult(status, existing)

    def get_operation(
        self,
        scope: str,
        operation_type: str,
        idempotency_key: str,
    ) -> IdempotencyOperation | None:
        """Retrieve an operation by its logical identity."""
        with self._connect() as connection:
            row = connection.execute(
                f"""
                SELECT {self._select_columns()}
                FROM idempotency_operations
                WHERE scope = ? AND operation_type = ?
                  AND idempotency_key = ?
                """,
                (scope, operation_type, idempotency_key),
            ).fetchone()

        return None if row is None else self._operation_from_row(row)

    def get_operation_by_id(
        self,
        operation_id: str,
    ) -> IdempotencyOperation | None:
        """Retrieve an operation by its durable identifier."""
        with self._connect() as connection:
            row = connection.execute(
                f"""
                SELECT {self._select_columns()}
                FROM idempotency_operations
                WHERE operation_id = ?
                """,
                (operation_id,),
            ).fetchone()

        return None if row is None else self._operation_from_row(row)

    def finalize_operation(
        self,
        operation: IdempotencyOperation,
    ) -> None:
        """Finalize a PENDING operation with a confirmed outcome."""
        if not isinstance(operation, IdempotencyOperation):
            raise TypeError("operation must be an IdempotencyOperation.")

        if operation.status not in (
            IdempotencyOperationStatus.SUCCEEDED,
            IdempotencyOperationStatus.FAILED,
            IdempotencyOperationStatus.UNKNOWN,
        ):
            raise ValueError("Finalization requires a terminal or UNKNOWN status.")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT scope, operation_type, idempotency_key,
                       request_fingerprint, status, created_at, updated_at
                FROM idempotency_operations
                WHERE operation_id = ?
                """,
                (operation.operation_id,),
            ).fetchone()

            if row is None:
                raise ValueError("Idempotency operation does not exist.")

            immutable_values = (
                operation.scope,
                operation.operation_type,
                operation.idempotency_key,
                operation.request_fingerprint,
            )
            if tuple(row[:4]) != immutable_values:
                raise ValueError("Operation identity fields cannot be changed.")

            persisted_created_at = self._deserialize_datetime(row[5])
            persisted_updated_at = self._deserialize_datetime(row[6])

            if operation.created_at != persisted_created_at:
                raise ValueError("Operation created_at cannot be changed.")

            if row[4] != IdempotencyOperationStatus.PENDING.value:
                raise ValueError("Only PENDING operations can be finalized.")

            if operation.updated_at <= persisted_updated_at:
                raise ValueError("Finalization updated_at must advance.")

            cursor = connection.execute(
                """
                UPDATE idempotency_operations
                SET status = ?, updated_at = ?,
                    result_payload_json = ?, error = ?
                WHERE operation_id = ? AND status = ?
                """,
                (
                    operation.status.value,
                    self._serialize_datetime(operation.updated_at),
                    self._serialize_payload(operation.result_payload),
                    operation.error,
                    operation.operation_id,
                    IdempotencyOperationStatus.PENDING.value,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Operation state changed before finalization.")

    def reconcile_operation(
        self,
        operation_id: str,
        outcome: IdempotencyOperationStatus,
        error: str | None = None,
        result_payload: dict | None = None,
    ) -> IdempotencyOperation:
        """Explicitly resolve UNKNOWN without invoking the side effect."""
        if outcome not in (
            IdempotencyOperationStatus.SUCCEEDED,
            IdempotencyOperationStatus.FAILED,
        ):
            raise ValueError("Reconciliation outcome must be SUCCEEDED or FAILED.")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                f"""
                SELECT {self._select_columns()}
                FROM idempotency_operations
                WHERE operation_id = ?
                """,
                (operation_id,),
            ).fetchone()

            if row is None:
                raise ValueError("Idempotency operation does not exist.")

            existing = self._operation_from_row(row)
            if existing.status is not IdempotencyOperationStatus.UNKNOWN:
                raise ValueError("Only UNKNOWN operations can be reconciled.")

            updated_at = datetime.now(timezone.utc)
            if updated_at <= existing.updated_at:
                updated_at = existing.updated_at + timedelta(microseconds=1)

            reconciled = IdempotencyOperation(
                operation_id=existing.operation_id,
                scope=existing.scope,
                operation_type=existing.operation_type,
                idempotency_key=existing.idempotency_key,
                request_fingerprint=existing.request_fingerprint,
                status=outcome,
                created_at=existing.created_at,
                updated_at=updated_at,
                result_payload=result_payload,
                error=error,
            )

            cursor = connection.execute(
                """
                UPDATE idempotency_operations
                SET status = ?, updated_at = ?,
                    result_payload_json = ?, error = ?
                WHERE operation_id = ? AND status = ?
                """,
                (
                    reconciled.status.value,
                    self._serialize_datetime(reconciled.updated_at),
                    self._serialize_payload(reconciled.result_payload),
                    reconciled.error,
                    operation_id,
                    IdempotencyOperationStatus.UNKNOWN.value,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Operation state changed during reconciliation.")

            return reconciled

    def list_operations(
        self,
        scope: str | None = None,
        operation_type: str | None = None,
    ) -> list[IdempotencyOperation]:
        """List operations in deterministic creation order."""
        conditions = []
        parameters = []

        if scope is not None:
            conditions.append("scope = ?")
            parameters.append(scope)

        if operation_type is not None:
            conditions.append("operation_type = ?")
            parameters.append(operation_type)

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions
            else ""
        )

        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT {self._select_columns()}
                FROM idempotency_operations
                {where_clause}
                ORDER BY created_at ASC, operation_id ASC
                """,
                parameters,
            ).fetchall()

        return [self._operation_from_row(row) for row in rows]
