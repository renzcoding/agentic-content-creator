import unittest
from dataclasses import FrozenInstanceError

from app.workflows import WorkflowStageOutcome, WorkflowStageStatus


class TestWorkflowStageOutcome(unittest.TestCase):
    def test_accepts_completed_outcome_with_output(self):
        output = {"task_id": "task-123"}

        outcome = WorkflowStageOutcome(
            status=WorkflowStageStatus.COMPLETED,
            output=output,
        )

        self.assertEqual(outcome.status, WorkflowStageStatus.COMPLETED)
        self.assertEqual(outcome.output, output)
        self.assertIsNone(outcome.error)

    def test_accepts_completed_outcome_with_none_output(self):
        outcome = WorkflowStageOutcome(
            status=WorkflowStageStatus.COMPLETED,
        )

        self.assertIsNone(outcome.output)
        self.assertIsNone(outcome.error)

    def test_accepts_failed_outcome(self):
        outcome = WorkflowStageOutcome(
            status=WorkflowStageStatus.FAILED,
            error="  Task execution failed  ",
        )

        self.assertEqual(outcome.status, WorkflowStageStatus.FAILED)
        self.assertIsNone(outcome.output)
        self.assertEqual(outcome.error, "Task execution failed")

    def test_rejects_invalid_status_type(self):
        with self.assertRaises(TypeError):
            WorkflowStageOutcome(status="completed")

    def test_rejects_pending_status(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(status=WorkflowStageStatus.PENDING)

    def test_rejects_in_progress_status(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(status=WorkflowStageStatus.IN_PROGRESS)

    def test_rejects_skipped_status(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(status=WorkflowStageStatus.SKIPPED)

    def test_failed_outcome_requires_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(status=WorkflowStageStatus.FAILED)

    def test_rejects_non_string_error(self):
        with self.assertRaises(TypeError):
            WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error=123,
            )

    def test_rejects_empty_failed_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error="  ",
            )

    def test_completed_outcome_rejects_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(
                status=WorkflowStageStatus.COMPLETED,
                error="Unexpected error",
            )

    def test_failed_outcome_rejects_output(self):
        with self.assertRaises(ValueError):
            WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                output={"partial": "result"},
                error="Task failed",
            )

    def test_outcome_is_immutable(self):
        outcome = WorkflowStageOutcome(
            status=WorkflowStageStatus.COMPLETED,
            output="done",
        )

        with self.assertRaises(FrozenInstanceError):
            outcome.status = WorkflowStageStatus.FAILED


if __name__ == "__main__":
    unittest.main()
