"""Test immutable workflow execution checkpoints."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from uuid import uuid4

from app.workflows.workflow_checkpoint import WorkflowCheckpoint


class TestWorkflowCheckpoint(unittest.TestCase):
    def setUp(self):
        self.execution_id = str(uuid4())
        self.created_at = datetime.now(timezone.utc)

    def create_checkpoint(self, **overrides):
        values = {
            "execution_id": self.execution_id,
            "stage_order": 1,
            "stage_name": "  Research  ",
            "checkpoint_sequence": 1,
            "schema_version": 1,
            "payload": {"result": {"items": [1, 2]}},
            "created_at": self.created_at,
        }
        values.update(overrides)
        return WorkflowCheckpoint(**values)

    def test_creates_valid_checkpoint(self):
        checkpoint = self.create_checkpoint()

        self.assertEqual(checkpoint.execution_id, self.execution_id)
        self.assertEqual(checkpoint.stage_name, "Research")
        self.assertEqual(checkpoint.stage_order, 1)
        self.assertEqual(checkpoint.checkpoint_sequence, 1)
        self.assertEqual(checkpoint.schema_version, 1)
        self.assertEqual(checkpoint.payload, {"result": {"items": [1, 2]}})
        self.assertIsNotNone(checkpoint.checkpoint_id)

    def test_generates_unique_checkpoint_ids(self):
        first = self.create_checkpoint()
        second = self.create_checkpoint()

        self.assertNotEqual(first.checkpoint_id, second.checkpoint_id)

    def test_normalizes_uuid_values(self):
        execution_id = self.execution_id.upper()
        checkpoint_id = str(uuid4()).upper()

        checkpoint = self.create_checkpoint(
            execution_id=execution_id,
            checkpoint_id=checkpoint_id,
        )

        self.assertEqual(checkpoint.execution_id, self.execution_id)
        self.assertEqual(checkpoint.checkpoint_id, checkpoint_id.lower())

    def test_defensively_copies_input_payload(self):
        payload = {"nested": {"items": [1, 2]}}
        checkpoint = self.create_checkpoint(payload=payload)

        payload["nested"]["items"].append(3)

        self.assertEqual(checkpoint.payload, {"nested": {"items": [1, 2]}})

    def test_payload_access_returns_fresh_copy(self):
        checkpoint = self.create_checkpoint()
        first_payload = checkpoint.payload
        first_payload["result"]["items"].append(3)

        self.assertEqual(
            checkpoint.payload,
            {"result": {"items": [1, 2]}},
        )

    def test_checkpoint_is_immutable(self):
        checkpoint = self.create_checkpoint()

        with self.assertRaises(FrozenInstanceError):
            checkpoint.stage_name = "Changed"

    def test_rejects_empty_checkpoint_id(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(checkpoint_id="")

    def test_exposes_canonical_payload_json(self):
        checkpoint = self.create_checkpoint(
            payload={"z": 1, "a": {"value": True}}
        )
        self.assertEqual(
            checkpoint.payload_json,
            '{"a":{"value":true},"z":1}',
        )

    def test_rejects_invalid_execution_id(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(execution_id="invalid")

    def test_rejects_non_uuid_v4_checkpoint_id(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(
                checkpoint_id="00000000-0000-0000-0000-000000000001"
            )

    def test_rejects_empty_stage_name(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(stage_name="  ")

    def test_rejects_non_string_stage_name(self):
        with self.assertRaises(TypeError):
            self.create_checkpoint(stage_name=123)

    def test_rejects_non_integer_positive_fields(self):
        for field in ("stage_order", "checkpoint_sequence", "schema_version"):
            with self.subTest(field=field):
                with self.assertRaises(TypeError):
                    self.create_checkpoint(**{field: "1"})

    def test_rejects_boolean_positive_fields(self):
        for field in ("stage_order", "checkpoint_sequence", "schema_version"):
            with self.subTest(field=field):
                with self.assertRaises(TypeError):
                    self.create_checkpoint(**{field: True})

    def test_rejects_non_positive_fields(self):
        for field in ("stage_order", "checkpoint_sequence", "schema_version"):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.create_checkpoint(**{field: 0})

    def test_rejects_unsupported_schema_version(self):
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            self.create_checkpoint(schema_version=2)

    def test_rejects_non_object_payload(self):
        with self.assertRaises(TypeError):
            self.create_checkpoint(payload=[1, 2])

    def test_rejects_non_string_payload_keys(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(payload={1: "invalid"})

    def test_rejects_unsupported_payload_values(self):
        with self.assertRaises(TypeError):
            self.create_checkpoint(payload={"value": object()})

    def test_rejects_non_finite_payload_numbers(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.create_checkpoint(payload={"value": value})

    def test_rejects_non_datetime_created_at(self):
        with self.assertRaises(TypeError):
            self.create_checkpoint(created_at="2026-01-01")

    def test_rejects_naive_created_at(self):
        with self.assertRaises(ValueError):
            self.create_checkpoint(created_at=datetime(2026, 1, 1))


if __name__ == "__main__":
    unittest.main()
