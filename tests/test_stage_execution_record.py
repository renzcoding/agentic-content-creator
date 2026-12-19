"""Test persisted workflow stage execution records."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.workflows.stage_execution_record import StageExecutionRecord
from app.workflows.workflow_stage_status import WorkflowStageStatus


class TestStageExecutionRecord(unittest.TestCase):
    def setUp(self):
        self.execution_id = str(uuid4())
        self.started_at = datetime.now(timezone.utc)

    def create_record(self, **overrides):
        values = {
            "execution_id": self.execution_id,
            "stage_name": "  Research  ",
            "stage_order": 1,
            "status": WorkflowStageStatus.IN_PROGRESS,
            "started_at": self.started_at,
        }
        values.update(overrides)
        return StageExecutionRecord(**values)

    def test_creates_valid_record(self):
        record = self.create_record()

        self.assertEqual(record.execution_id, self.execution_id)
        self.assertEqual(record.stage_name, "Research")
        self.assertEqual(record.stage_order, 1)
        self.assertEqual(record.status, WorkflowStageStatus.IN_PROGRESS)
        self.assertIsNone(record.finished_at)
        self.assertIsNone(record.error)

    def test_normalizes_execution_id(self):
        record = self.create_record(
            execution_id=self.execution_id.upper()
        )

        self.assertEqual(record.execution_id, self.execution_id)

    def test_accepts_completed_record(self):
        finished_at = self.started_at + timedelta(seconds=5)
        record = self.create_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=finished_at,
        )

        self.assertEqual(record.finished_at, finished_at)

    def test_accepts_failed_record_with_error(self):
        record = self.create_record(
            status=WorkflowStageStatus.FAILED,
            finished_at=self.started_at,
            error="  Stage failed  ",
        )

        self.assertEqual(record.error, "Stage failed")

    def test_accepts_pending_record(self):
        record = self.create_record(
            status=WorkflowStageStatus.PENDING
        )

        self.assertEqual(record.status, WorkflowStageStatus.PENDING)

    def test_accepts_skipped_record(self):
        record = self.create_record(
            status=WorkflowStageStatus.SKIPPED,
            finished_at=self.started_at,
        )

        self.assertEqual(record.status, WorkflowStageStatus.SKIPPED)

    def test_rejects_non_string_execution_id(self):
        with self.assertRaises(ValueError):
            self.create_record(execution_id=123)

    def test_rejects_invalid_execution_id(self):
        with self.assertRaises(ValueError):
            self.create_record(execution_id="invalid")

    def test_rejects_non_uuid_v4_execution_id(self):
        with self.assertRaises(ValueError):
            self.create_record(
                execution_id="00000000-0000-0000-0000-000000000001"
            )

    def test_rejects_empty_stage_name(self):
        with self.assertRaises(ValueError):
            self.create_record(stage_name="  ")

    def test_rejects_non_string_stage_name(self):
        with self.assertRaises(TypeError):
            self.create_record(stage_name=123)

    def test_rejects_non_integer_stage_order(self):
        with self.assertRaises(TypeError):
            self.create_record(stage_order="1")

    def test_rejects_boolean_stage_order(self):
        with self.assertRaises(TypeError):
            self.create_record(stage_order=True)

    def test_rejects_non_positive_stage_order(self):
        with self.assertRaises(ValueError):
            self.create_record(stage_order=0)

    def test_rejects_invalid_status(self):
        with self.assertRaises(TypeError):
            self.create_record(status="completed")

    def test_rejects_non_datetime_started_at(self):
        with self.assertRaises(TypeError):
            self.create_record(started_at="2026-01-01")

    def test_rejects_naive_started_at(self):
        with self.assertRaises(ValueError):
            self.create_record(
                started_at=datetime(2026, 1, 1)
            )

    def test_rejects_non_datetime_finished_at(self):
        with self.assertRaises(TypeError):
            self.create_record(
                finished_at="2026-01-01"
            )

    def test_rejects_naive_finished_at(self):
        with self.assertRaises(ValueError):
            self.create_record(
                finished_at=datetime(2026, 1, 1)
            )

    def test_rejects_finished_at_before_started_at(self):
        with self.assertRaises(ValueError):
            self.create_record(
                finished_at=self.started_at - timedelta(seconds=1)
            )

    def test_failed_record_requires_error(self):
        with self.assertRaises(ValueError):
            self.create_record(
                status=WorkflowStageStatus.FAILED,
                finished_at=self.started_at,
            )

    def test_only_failed_record_may_contain_error(self):
        with self.assertRaises(ValueError):
            self.create_record(error="Unexpected error")

    def test_rejects_non_string_error(self):
        with self.assertRaises(TypeError):
            self.create_record(
                status=WorkflowStageStatus.FAILED,
                finished_at=self.started_at,
                error=123,
            )

    def test_rejects_empty_error(self):
        with self.assertRaises(ValueError):
            self.create_record(
                status=WorkflowStageStatus.FAILED,
                error="  ",
            )

    def test_record_is_immutable(self):
        record = self.create_record()

        with self.assertRaises(FrozenInstanceError):
            record.stage_name = "Changed"


if __name__ == "__main__":
    unittest.main()
