import unittest
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import UUID

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class TestWorkflowLifecycleManager(unittest.TestCase):
    def setUp(self):
        from app.workflows.workflow_lifecycle_manager import (
            WorkflowLifecycleManager,
        )

        self.manager_class = WorkflowLifecycleManager
        self.manager = self.manager_class()

    def test_initializes_with_pending_status(self):
        self.assertEqual(self.manager.status, WorkflowStatus.PENDING)

    def test_generates_uuid_v4_by_default(self):
        parsed_id = UUID(self.manager.workflow_id)

        self.assertEqual(parsed_id.version, 4)

    def test_accepts_workflow_id_from_context(self):
        context = WorkflowContext()

        manager = self.manager_class(context=context)

        self.assertEqual(manager.workflow_id, context.workflow_id)

    def test_rejects_invalid_context(self):
        with self.assertRaises(TypeError):
            self.manager_class(context="invalid")

    def test_initializes_timezone_aware_timestamps(self):
        self.assertIsInstance(self.manager.created_at, datetime)
        self.assertIsInstance(self.manager.updated_at, datetime)
        self.assertIsNotNone(self.manager.created_at.tzinfo)
        self.assertIsNotNone(self.manager.updated_at.tzinfo)

    def test_starts_pending_workflow(self):
        self.manager.start()

        self.assertEqual(self.manager.status, WorkflowStatus.IN_PROGRESS)

    def test_completes_in_progress_workflow(self):
        self.manager.start()
        self.manager.complete()

        self.assertEqual(self.manager.status, WorkflowStatus.COMPLETED)

    def test_fails_in_progress_workflow(self):
        self.manager.start()
        self.manager.fail("Execution failed")

        self.assertEqual(self.manager.status, WorkflowStatus.FAILED)
        self.assertEqual(self.manager.error, "Execution failed")

    def test_rejects_empty_failure_error(self):
        self.manager.start()

        for error in ("", " ", None, 123):
            with self.subTest(error=error):
                with self.assertRaises(ValueError):
                    self.manager.fail(error)

    def test_cancels_pending_workflow(self):
        self.manager.cancel()

        self.assertEqual(self.manager.status, WorkflowStatus.CANCELLED)

    def test_cancels_in_progress_workflow(self):
        self.manager.start()
        self.manager.cancel()

        self.assertEqual(self.manager.status, WorkflowStatus.CANCELLED)

    def test_cancels_workflow_awaiting_human_review(self):
        self.manager.start()
        self.manager.request_human_review()
        self.manager.cancel()

        self.assertEqual(self.manager.status, WorkflowStatus.CANCELLED)

    def test_requests_human_review(self):
        self.manager.start()
        self.manager.request_human_review()

        self.assertEqual(
            self.manager.status,
            WorkflowStatus.NEEDS_HUMAN_REVIEW,
        )

    def test_resumes_workflow_after_human_review(self):
        self.manager.start()
        self.manager.request_human_review()
        self.manager.resume()

        self.assertEqual(self.manager.status, WorkflowStatus.IN_PROGRESS)

    def test_rejects_start_from_invalid_status(self):
        self.manager.start()

        with self.assertRaises(ValueError):
            self.manager.start()

    def test_rejects_completion_from_invalid_status(self):
        with self.assertRaises(ValueError):
            self.manager.complete()

    def test_rejects_failure_from_invalid_status(self):
        with self.assertRaises(ValueError):
            self.manager.fail("Execution failed")

    def test_rejects_human_review_from_invalid_status(self):
        with self.assertRaises(ValueError):
            self.manager.request_human_review()

    def test_rejects_resume_without_human_review(self):
        with self.assertRaises(ValueError):
            self.manager.resume()

    def test_rejects_cancellation_from_terminal_status(self):
        self.manager.start()
        self.manager.complete()

        with self.assertRaises(ValueError):
            self.manager.cancel()

    def test_rejects_completion_after_human_review(self):
        self.manager.start()
        self.manager.request_human_review()

        with self.assertRaises(ValueError):
            self.manager.complete()

    def test_updates_timestamp_after_transition(self):
        original_updated_at = self.manager.updated_at

        self.manager.start()

        self.assertGreaterEqual(
            self.manager.updated_at,
            original_updated_at,
        )

    def test_preserves_created_at_after_transition(self):
        original_created_at = self.manager.created_at

        self.manager.start()

        self.assertEqual(self.manager.created_at, original_created_at)

    def test_uses_injected_transition_policy(self):
        policy = Mock(spec=WorkflowStatusTransitionPolicy)
        policy.can_transition.return_value = True

        manager = self.manager_class(transition_policy=policy)
        manager.start()

        policy.validate_transition.assert_called_once_with(
            WorkflowStatus.PENDING,
            WorkflowStatus.IN_PROGRESS,
        )

    def test_rejects_invalid_transition_policy(self):
        with self.assertRaises(TypeError):
            self.manager_class(transition_policy="invalid")


if __name__ == "__main__":
    unittest.main()
