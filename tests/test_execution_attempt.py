"""Test the immutable ExecutionAttempt domain contract."""

import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.workflows.execution_attempt import ExecutionAttempt
from app.workflows.workflow_status import WorkflowStatus


class TestExecutionAttempt(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow_id = str(UUID("12345678-1234-4234-8234-123456789abc"))
        self.started_at = datetime.now(timezone.utc)

    def test_generates_execution_id_when_not_provided(self) -> None:
        attempt = ExecutionAttempt(
            workflow_id=self.workflow_id,
            attempt_number=1,
            status=WorkflowStatus.IN_PROGRESS,
            started_at=self.started_at,
        )

        parsed_id = UUID(attempt.execution_id)

        self.assertEqual(parsed_id.version, 4)

    def test_normalizes_execution_and_workflow_ids(self) -> None:
        execution_id = "ABCDEFAB-1234-4234-8234-123456789ABC"
        workflow_id = "12345678-1234-4234-8234-123456789ABC"

        attempt = ExecutionAttempt(
            execution_id=execution_id,
            workflow_id=workflow_id,
            attempt_number=1,
            status=WorkflowStatus.PENDING,
            started_at=self.started_at,
        )

        self.assertEqual(
            attempt.execution_id,
            execution_id.lower(),
        )
        self.assertEqual(
            attempt.workflow_id,
            workflow_id.lower(),
        )

    def test_rejects_invalid_execution_id(self) -> None:
        with self.assertRaises(ValueError):
            ExecutionAttempt(
                execution_id="invalid",
                workflow_id=self.workflow_id,
                attempt_number=1,
                status=WorkflowStatus.PENDING,
                started_at=self.started_at,
            )

    def test_rejects_non_uuid_v4_workflow_id(self) -> None:
        with self.assertRaises(ValueError):
            ExecutionAttempt(
                workflow_id="12345678-1234-1234-8234-123456789abc",
                attempt_number=1,
                status=WorkflowStatus.PENDING,
                started_at=self.started_at,
            )

    def test_requires_positive_attempt_number(self) -> None:
        for attempt_number in (0, -1):
            with self.subTest(attempt_number=attempt_number):
                with self.assertRaises(ValueError):
                    ExecutionAttempt(
                        workflow_id=self.workflow_id,
                        attempt_number=attempt_number,
                        status=WorkflowStatus.PENDING,
                        started_at=self.started_at,
                    )

    def test_rejects_boolean_attempt_number(self) -> None:
        with self.assertRaises(TypeError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=True,
                status=WorkflowStatus.PENDING,
                started_at=self.started_at,
            )

    def test_requires_workflow_status_enum(self) -> None:
        with self.assertRaises(TypeError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=1,
                status="in_progress",
                started_at=self.started_at,
            )

    def test_accepts_optional_finished_at_and_error(self) -> None:
        finished_at = self.started_at + timedelta(seconds=5)

        attempt = ExecutionAttempt(
            workflow_id=self.workflow_id,
            attempt_number=1,
            status=WorkflowStatus.FAILED,
            started_at=self.started_at,
            finished_at=finished_at,
            error="Execution failed.",
        )

        self.assertEqual(attempt.finished_at, finished_at)
        self.assertEqual(attempt.error, "Execution failed.")

    def test_rejects_finished_at_before_started_at(self) -> None:
        with self.assertRaises(ValueError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=1,
                status=WorkflowStatus.FAILED,
                started_at=self.started_at,
                finished_at=self.started_at - timedelta(seconds=1),
                error="Execution failed.",
            )


    def test_rejects_timezone_naive_started_at(self) -> None:
        naive_started_at = datetime.now()

        with self.assertRaises(ValueError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=1,
                status=WorkflowStatus.PENDING,
                started_at=naive_started_at,
            )

    def test_rejects_timezone_naive_finished_at(self) -> None:
        naive_finished_at = datetime.now()

        with self.assertRaises(ValueError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=1,
                status=WorkflowStatus.FAILED,
                started_at=self.started_at,
                finished_at=naive_finished_at,
                error="Execution failed.",
            )

    def test_execution_attempt_is_immutable(self) -> None:
        attempt = ExecutionAttempt(
            workflow_id=self.workflow_id,
            attempt_number=1,
            status=WorkflowStatus.IN_PROGRESS,
            started_at=self.started_at,
        )

        with self.assertRaises(FrozenInstanceError):
            attempt.attempt_number = 2


    def test_failed_attempt_requires_error(self) -> None:
        with self.assertRaises(ValueError):
            ExecutionAttempt(
                workflow_id=self.workflow_id,
                attempt_number=1,
                status=WorkflowStatus.FAILED,
                started_at=self.started_at,
            )

    def test_only_failed_attempt_may_contain_error(self) -> None:
        for status in (
            WorkflowStatus.PENDING,
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.COMPLETED,
            WorkflowStatus.CANCELLED,
            WorkflowStatus.NEEDS_HUMAN_REVIEW,
        ):
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    ExecutionAttempt(
                        workflow_id=self.workflow_id,
                        attempt_number=1,
                        status=status,
                        started_at=self.started_at,
                        error="Unexpected error.",
                    )


if __name__ == "__main__":
    unittest.main()
