"""Test idempotency domain models and request fingerprints."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

from app.workflows.idempotency_claim_result import IdempotencyClaimResult
from app.workflows.idempotency_claim_status import IdempotencyClaimStatus
from app.workflows.idempotency_operation import IdempotencyOperation
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)
from app.workflows.idempotency_request_fingerprint import (
    create_request_fingerprint,
)


class TestIdempotencyRequestFingerprint(unittest.TestCase):
    def test_object_key_order_does_not_change_fingerprint(self):
        self.assertEqual(
            create_request_fingerprint({"a": 1, "b": {"x": True}}),
            create_request_fingerprint({"b": {"x": True}, "a": 1}),
        )

    def test_different_values_produce_different_fingerprints(self):
        self.assertNotEqual(
            create_request_fingerprint({"value": 1}),
            create_request_fingerprint({"value": 2}),
        )

    def test_rejects_non_finite_numbers(self):
        with self.assertRaises(ValueError):
            create_request_fingerprint({"value": float("nan")})

    def test_rejects_unsupported_values(self):
        with self.assertRaises(TypeError):
            create_request_fingerprint({"value": object()})

    def test_rejects_non_string_object_keys(self):
        with self.assertRaises(ValueError):
            create_request_fingerprint({1: "value"})

    def test_rejects_non_dictionary_request(self):
        with self.assertRaises(TypeError):
            create_request_fingerprint([])


class TestIdempotencyOperation(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.fingerprint = create_request_fingerprint({"task": "publish"})

    def create_operation(self, **overrides):
        values = {
            "scope": "account-1",
            "operation_type": "publish",
            "idempotency_key": "request-1",
            "request_fingerprint": self.fingerprint,
            "status": IdempotencyOperationStatus.PENDING,
            "created_at": self.now,
            "updated_at": self.now,
        }
        values.update(overrides)
        return IdempotencyOperation(**values)

    def test_creates_pending_operation_with_uuid_v4(self):
        operation = self.create_operation()
        self.assertEqual(operation.status, IdempotencyOperationStatus.PENDING)
        self.assertEqual(len(operation.operation_id), 36)

    def test_rejects_naive_timestamps(self):
        with self.assertRaises(ValueError):
            self.create_operation(created_at=datetime.now())

    def test_rejects_invalid_fingerprint(self):
        with self.assertRaises(ValueError):
            self.create_operation(request_fingerprint="invalid")

    def test_rejects_updated_at_before_created_at(self):
        with self.assertRaises(ValueError):
            self.create_operation(updated_at=self.now - timedelta(seconds=1))

    def test_pending_rejects_outcome_fields(self):
        with self.assertRaises(ValueError):
            self.create_operation(error="failed")

    def test_failed_requires_error(self):
        with self.assertRaises(ValueError):
            self.create_operation(status=IdempotencyOperationStatus.FAILED)

    def test_unknown_requires_error(self):
        with self.assertRaises(ValueError):
            self.create_operation(status=IdempotencyOperationStatus.UNKNOWN)

    def test_succeeded_accepts_result_payload(self):
        operation = self.create_operation(
            status=IdempotencyOperationStatus.SUCCEEDED,
            result_payload={"remote_id": "123"},
        )
        self.assertEqual(operation.result_payload, {"remote_id": "123"})

    def test_result_payload_is_defensively_copied(self):
        payload = {"nested": {"value": 1}}
        operation = self.create_operation(
            status=IdempotencyOperationStatus.SUCCEEDED,
            result_payload=payload,
        )
        payload["nested"]["value"] = 2
        self.assertEqual(operation.result_payload["nested"]["value"], 1)

        returned = operation.result_payload
        returned["nested"]["value"] = 3
        self.assertEqual(operation.result_payload["nested"]["value"], 1)

    def test_rejects_non_finite_result_values(self):
        with self.assertRaises(ValueError):
            self.create_operation(
                status=IdempotencyOperationStatus.SUCCEEDED,
                result_payload={"value": float("inf")},
            )

    def test_operation_is_immutable(self):
        operation = self.create_operation()
        with self.assertRaises(FrozenInstanceError):
            operation.scope = "changed"


class TestIdempotencyClaimResult(unittest.TestCase):
    def test_claimed_requires_pending_operation(self):
        now = datetime.now(timezone.utc)
        operation = IdempotencyOperation(
            scope="account",
            operation_type="publish",
            idempotency_key="key",
            request_fingerprint=create_request_fingerprint({"x": 1}),
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=now,
            updated_at=now,
        )
        with self.assertRaises(ValueError):
            IdempotencyClaimResult(IdempotencyClaimStatus.CLAIMED, operation)

    def test_existing_accepts_completed_operation(self):
        now = datetime.now(timezone.utc)
        operation = IdempotencyOperation(
            scope="account",
            operation_type="publish",
            idempotency_key="key",
            request_fingerprint=create_request_fingerprint({"x": 1}),
            status=IdempotencyOperationStatus.SUCCEEDED,
            created_at=now,
            updated_at=now,
        )
        result = IdempotencyClaimResult(IdempotencyClaimStatus.EXISTING, operation)
        self.assertIs(result.operation, operation)


if __name__ == "__main__":
    unittest.main()
