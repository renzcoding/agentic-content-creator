"""Test the WorkflowExecution domain contract."""

import unittest
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.workflows.workflow_execution import WorkflowExecution
from app.workflows.workflow_status import WorkflowStatus

class TestWorkflowExecution(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow_id = "12345678-1234-4234-8234-123456789abc"
        self.created_at = datetime.now(timezone.utc)

    def test_creates_execution_with_default_values(self) -> None:
        execution = WorkflowExecution(
            workflow_id=self.workflow_id,
        )

        self.assertEqual(execution.status, WorkflowStatus.PENDING)
        self.assertIsInstance(execution.created_at, datetime)
        self.assertIsInstance(execution.updated_at, datetime)
        self.assertEqual(execution.metadata, {})
        self.assertEqual(execution.workflow_id, self.workflow_id)

    def test_normalizes_workflow_id(self) -> None:
        execution = WorkflowExecution(
            workflow_id=self.workflow_id.upper(),
        )

        self.assertEqual(execution.workflow_id, self.workflow_id)

    def test_rejects_invalid_workflow_id(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(workflow_id="invalid")

    def test_rejects_non_uuid_v4_workflow_id(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(
                workflow_id="12345678-1234-1234-8234-123456789abc",
            )

    def test_rejects_non_string_workflow_id(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(workflow_id=123)

    def test_requires_workflow_status_enum(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                status="pending",
            )

    def test_accepts_explicit_status_and_timestamps(self) -> None:
        updated_at = self.created_at + timedelta(seconds=5)

        execution = WorkflowExecution(
            workflow_id=self.workflow_id,
            status=WorkflowStatus.IN_PROGRESS,
            created_at=self.created_at,
            updated_at=updated_at,
        )

        self.assertEqual(execution.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(execution.created_at, self.created_at)
        self.assertEqual(execution.updated_at, updated_at)

    def test_rejects_naive_created_at(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                created_at=datetime.now(),
            )

    def test_rejects_naive_updated_at(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                updated_at=datetime.now(),
            )

    def test_rejects_updated_at_before_created_at(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                created_at=self.created_at,
                updated_at=self.created_at - timedelta(seconds=1),
            )

    def test_rejects_non_dictionary_metadata(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                metadata=[],
            )

    def test_rejects_non_string_metadata_keys(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                metadata={1: "invalid"},
            )

    def test_rejects_empty_metadata_keys(self) -> None:
        with self.assertRaises(ValueError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                metadata={" ": "invalid"},
            )

    def test_deep_copies_metadata(self) -> None:
        metadata = {"settings": {"mode": "local"}}

        execution = WorkflowExecution(
            workflow_id=self.workflow_id,
            metadata=metadata,
        )

        metadata["settings"]["mode"] = "changed"

        self.assertEqual(
            execution.metadata["settings"]["mode"],
            "local",
        )

    def test_generates_timezone_aware_default_timestamps(self) -> None:
        execution = WorkflowExecution(
            workflow_id=self.workflow_id,
        )

        self.assertIsNotNone(execution.created_at.tzinfo)
        self.assertIsNotNone(execution.updated_at.tzinfo)
        self.assertEqual(execution.created_at.utcoffset(), timedelta(0))
        self.assertEqual(execution.updated_at.utcoffset(), timedelta(0))


    def test_rejects_non_datetime_created_at(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                created_at="invalid",
            )

    def test_rejects_non_datetime_updated_at(self) -> None:
        with self.assertRaises(TypeError):
            WorkflowExecution(
                workflow_id=self.workflow_id,
                updated_at="invalid",
            )

    def test_deep_copies_nested_metadata(self) -> None:
        metadata = {"settings": {"features": ["a", "b"]}}
        execution = WorkflowExecution(
            workflow_id=self.workflow_id,
            metadata=metadata,
        )

        metadata["settings"]["features"].append("c")

        self.assertEqual(
            execution.metadata["settings"]["features"],
            ["a", "b"],
        )

if __name__ == "__main__":
    unittest.main()
