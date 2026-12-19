"""Test SQLite idempotency persistence and concurrency boundaries."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier

from app.workflows.idempotency_claim_status import IdempotencyClaimStatus
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)
from app.workflows.idempotency_request_fingerprint import (
    create_request_fingerprint,
)
from app.workflows.sqlite_idempotency_repository import (
    SQLiteIdempotencyRepository,
)


class TestSQLiteIdempotencyRepository(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = str(
            Path(self.temp_directory.name) / "idempotency.db"
        )
        self.repository = SQLiteIdempotencyRepository(self.database_path)
        self.now = datetime.now(timezone.utc)
        self.request = {"message": "hello", "target": "channel-1"}
        self.fingerprint = create_request_fingerprint(self.request)

    def tearDown(self):
        self.temp_directory.cleanup()

    def create_operation(
        self,
        *,
        key="key-1",
        request=None,
        status=IdempotencyOperationStatus.PENDING,
        created_at=None,
        updated_at=None,
        error=None,
        result_payload=None,
        operation_id=None,
    ):
        request = self.request if request is None else request
        created_at = self.now if created_at is None else created_at
        updated_at = created_at if updated_at is None else updated_at

        return IdempotencyOperation(
            scope="account-1",
            operation_type="publish",
            idempotency_key=key,
            request_fingerprint=create_request_fingerprint(request),
            status=status,
            created_at=created_at,
            updated_at=updated_at,
            error=error,
            result_payload=result_payload,
            operation_id=operation_id,
        )

    def test_claim_inserts_new_pending_operation(self):
        operation = self.create_operation()
        result = self.repository.claim_operation(operation)

        self.assertEqual(result.status, IdempotencyClaimStatus.CLAIMED)
        self.assertEqual(result.operation.operation_id, operation.operation_id)
        self.assertEqual(
            self.repository.get_operation_by_id(operation.operation_id),
            operation,
        )

    def test_operation_survives_repository_recreation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        recreated_repository = SQLiteIdempotencyRepository(
            self.database_path
        )

        persisted = recreated_repository.get_operation(
            operation.scope,
            operation.operation_type,
            operation.idempotency_key,
        )

        self.assertEqual(persisted, operation)

        duplicate = self.create_operation()
        result = recreated_repository.claim_operation(duplicate)

        self.assertEqual(result.status, IdempotencyClaimStatus.EXISTING)
        self.assertEqual(
            result.operation.operation_id,
            operation.operation_id,
        )

    def test_matching_duplicate_returns_existing(self):
        original = self.create_operation()
        self.repository.claim_operation(original)

        duplicate = self.create_operation()
        result = self.repository.claim_operation(duplicate)

        self.assertEqual(result.status, IdempotencyClaimStatus.EXISTING)
        self.assertEqual(result.operation.operation_id, original.operation_id)

    def test_different_fingerprint_returns_conflict(self):
        original = self.create_operation()
        self.repository.claim_operation(original)

        conflicting = self.create_operation(
            request={"message": "different", "target": "channel-1"}
        )
        result = self.repository.claim_operation(conflicting)

        self.assertEqual(result.status, IdempotencyClaimStatus.CONFLICT)
        self.assertEqual(result.operation.operation_id, original.operation_id)

    def test_scope_is_part_of_logical_identity(self):
        original = self.create_operation()
        self.repository.claim_operation(original)

        other_scope = IdempotencyOperation(
            scope="account-2",
            operation_type=original.operation_type,
            idempotency_key=original.idempotency_key,
            request_fingerprint=original.request_fingerprint,
            status=IdempotencyOperationStatus.PENDING,
            created_at=self.now,
            updated_at=self.now,
        )
        result = self.repository.claim_operation(other_scope)
        self.assertEqual(result.status, IdempotencyClaimStatus.CLAIMED)

    def test_operation_type_is_part_of_logical_identity(self):
        original = self.create_operation()
        self.repository.claim_operation(original)

        other_type = IdempotencyOperation(
            scope=original.scope,
            operation_type="archive",
            idempotency_key=original.idempotency_key,
            request_fingerprint=original.request_fingerprint,
            status=IdempotencyOperationStatus.PENDING,
            created_at=self.now,
            updated_at=self.now,
        )
        result = self.repository.claim_operation(other_type)
        self.assertEqual(result.status, IdempotencyClaimStatus.CLAIMED)

    def test_claim_rejects_non_pending_operation(self):
        operation = self.create_operation(
            status=IdempotencyOperationStatus.SUCCEEDED,
            result_payload={"id": "remote-1"},
        )
        with self.assertRaises(ValueError):
            self.repository.claim_operation(operation)

    def test_finalize_succeeded_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        completed = self.create_operation(
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=self.now,
            updated_at=self.now + timedelta(seconds=1),
            result_payload={"remote_id": "remote-1"},
            operation_id=operation.operation_id,
        )

        self.repository.finalize_operation(completed)
        persisted = self.repository.get_operation_by_id(operation.operation_id)

        self.assertEqual(persisted.status, IdempotencyOperationStatus.SUCCEEDED)
        self.assertEqual(persisted.result_payload, {"remote_id": "remote-1"})

    def test_finalize_failed_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        failed = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.FAILED,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
            error="Provider rejected the request.",
        )
        self.repository.finalize_operation(failed)

        persisted = self.repository.get_operation_by_id(operation.operation_id)
        self.assertEqual(persisted.status, IdempotencyOperationStatus.FAILED)

    def test_finalize_unknown_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        unknown = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.UNKNOWN,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
            error="Provider outcome is uncertain.",
        )
        self.repository.finalize_operation(unknown)

        persisted = self.repository.get_operation_by_id(operation.operation_id)
        self.assertEqual(persisted.status, IdempotencyOperationStatus.UNKNOWN)

    def test_finalization_rejects_terminal_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        completed = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
        )
        self.repository.finalize_operation(completed)

        with self.assertRaises(ValueError):
            self.repository.finalize_operation(completed)

    def test_finalization_rejects_changed_identity(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        changed = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope="different-scope",
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
        )
        with self.assertRaises(ValueError):
            self.repository.finalize_operation(changed)

    def test_finalization_rejects_non_advancing_timestamp(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        completed = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=operation.created_at,
            updated_at=operation.updated_at,
        )
        with self.assertRaises(ValueError):
            self.repository.finalize_operation(completed)

    def test_reconciliation_resolves_unknown_to_succeeded(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        unknown = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.UNKNOWN,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
            error="Outcome uncertain.",
        )
        self.repository.finalize_operation(unknown)

        reconciled = self.repository.reconcile_operation(
            operation.operation_id,
            IdempotencyOperationStatus.SUCCEEDED,
            result_payload={"remote_id": "confirmed"},
        )
        self.assertEqual(
            reconciled.status,
            IdempotencyOperationStatus.SUCCEEDED,
        )
        self.assertEqual(
            self.repository.get_operation_by_id(operation.operation_id),
            reconciled,
        )

    def test_reconciliation_resolves_unknown_to_failed(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        unknown = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.UNKNOWN,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
            error="Outcome uncertain.",
        )
        self.repository.finalize_operation(unknown)

        reconciled = self.repository.reconcile_operation(
            operation.operation_id,
            IdempotencyOperationStatus.FAILED,
            error="Provider confirmed rejection.",
        )
        self.assertEqual(reconciled.status, IdempotencyOperationStatus.FAILED)

    def test_reconciliation_rejects_pending_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        with self.assertRaises(ValueError):
            self.repository.reconcile_operation(
                operation.operation_id,
                IdempotencyOperationStatus.SUCCEEDED,
            )

    def test_reconciliation_rejects_unknown_outcome(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        with self.assertRaises(ValueError):
            self.repository.reconcile_operation(
                operation.operation_id,
                IdempotencyOperationStatus.UNKNOWN,
                error="Still uncertain.",
            )

    def test_reconciliation_rejects_terminal_operation(self):
        operation = self.create_operation()
        self.repository.claim_operation(operation)

        completed = IdempotencyOperation(
            operation_id=operation.operation_id,
            scope=operation.scope,
            operation_type=operation.operation_type,
            idempotency_key=operation.idempotency_key,
            request_fingerprint=operation.request_fingerprint,
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=operation.created_at,
            updated_at=self.now + timedelta(seconds=1),
        )
        self.repository.finalize_operation(completed)

        with self.assertRaises(ValueError):
            self.repository.reconcile_operation(
                operation.operation_id,
                IdempotencyOperationStatus.FAILED,
                error="Cannot reconcile terminal operation.",
            )

    def test_list_operations_filters_and_orders(self):
        first = self.create_operation(key="first")
        second = self.create_operation(key="second")
        other = IdempotencyOperation(
            scope="account-2",
            operation_type="archive",
            idempotency_key="third",
            request_fingerprint=self.fingerprint,
            status=IdempotencyOperationStatus.PENDING,
            created_at=self.now + timedelta(seconds=1),
            updated_at=self.now + timedelta(seconds=1),
        )

        self.repository.claim_operation(first)
        self.repository.claim_operation(second)
        self.repository.claim_operation(other)

        filtered = self.repository.list_operations(
            scope="account-1",
            operation_type="publish",
        )
        self.assertEqual(
            {item.idempotency_key for item in filtered},
            {"first", "second"},
        )
        self.assertEqual(len(self.repository.list_operations()), 3)

    def test_concurrent_claims_only_one_wins(self):
        barrier = Barrier(2)

        def claim():
            repository = SQLiteIdempotencyRepository(self.database_path)
            operation = self.create_operation()
            barrier.wait()
            return repository.claim_operation(operation)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: claim(), range(2)))

        statuses = [result.status for result in results]
        self.assertEqual(statuses.count(IdempotencyClaimStatus.CLAIMED), 1)
        self.assertEqual(statuses.count(IdempotencyClaimStatus.EXISTING), 1)
        self.assertEqual(len(self.repository.list_operations()), 1)

    def test_database_is_separate_from_workflow_database(self):
        self.assertEqual(
            Path(self.database_path).name,
            "idempotency.db",
        )
        self.assertNotIn("workflow_executions", self.database_path)


if __name__ == "__main__":
    unittest.main()
