import unittest

from app.workflows import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class TestWorkflowStatusTransitionPolicy(unittest.TestCase):
    def setUp(self):
        self.policy = WorkflowStatusTransitionPolicy()

    def test_accepts_all_allowed_transitions(self):
        allowed_transitions = {
            WorkflowStatus.PENDING: {
                WorkflowStatus.IN_PROGRESS,
                WorkflowStatus.CANCELLED,
            },
            WorkflowStatus.IN_PROGRESS: {
                WorkflowStatus.COMPLETED,
                WorkflowStatus.FAILED,
                WorkflowStatus.CANCELLED,
                WorkflowStatus.NEEDS_HUMAN_REVIEW,
            },
            WorkflowStatus.NEEDS_HUMAN_REVIEW: {
                WorkflowStatus.IN_PROGRESS,
                WorkflowStatus.CANCELLED,
            },
        }

        for current_status, target_statuses in allowed_transitions.items():
            for target_status in target_statuses:
                with self.subTest(
                    current=current_status,
                    target=target_status,
                ):
                    self.assertTrue(
                        self.policy.can_transition(
                            current_status,
                            target_status,
                        )
                    )
                    self.assertIsNone(
                        self.policy.validate_transition(
                            current_status,
                            target_status,
                        )
                    )

    def test_rejects_all_terminal_status_transitions(self):
        terminal_statuses = {
            WorkflowStatus.COMPLETED,
            WorkflowStatus.FAILED,
            WorkflowStatus.CANCELLED,
        }

        for current_status in terminal_statuses:
            for target_status in WorkflowStatus:
                with self.subTest(
                    current=current_status,
                    target=target_status,
                ):
                    self.assertFalse(
                        self.policy.can_transition(
                            current_status,
                            target_status,
                        )
                    )
                    with self.assertRaises(ValueError):
                        self.policy.validate_transition(
                            current_status,
                            target_status,
                        )

    def test_rejects_other_invalid_transitions(self):
        invalid_transitions = [
            (WorkflowStatus.PENDING, WorkflowStatus.COMPLETED),
            (WorkflowStatus.PENDING, WorkflowStatus.FAILED),
            (WorkflowStatus.PENDING, WorkflowStatus.NEEDS_HUMAN_REVIEW),
            (WorkflowStatus.IN_PROGRESS, WorkflowStatus.PENDING),
            (WorkflowStatus.NEEDS_HUMAN_REVIEW, WorkflowStatus.COMPLETED),
            (WorkflowStatus.NEEDS_HUMAN_REVIEW, WorkflowStatus.FAILED),
            (WorkflowStatus.NEEDS_HUMAN_REVIEW, WorkflowStatus.PENDING),
        ]

        for current_status, target_status in invalid_transitions:
            with self.subTest(
                current=current_status,
                target=target_status,
            ):
                self.assertFalse(
                    self.policy.can_transition(
                        current_status,
                        target_status,
                    )
                )
                with self.assertRaises(ValueError):
                    self.policy.validate_transition(
                        current_status,
                        target_status,
                    )

    def test_rejects_invalid_current_status_type(self):
        with self.assertRaises(TypeError):
            self.policy.can_transition("pending", WorkflowStatus.IN_PROGRESS)

        with self.assertRaises(TypeError):
            self.policy.validate_transition(
                "pending",
                WorkflowStatus.IN_PROGRESS,
            )

    def test_rejects_invalid_target_status_type(self):
        with self.assertRaises(TypeError):
            self.policy.can_transition(
                WorkflowStatus.PENDING,
                "in_progress",
            )

        with self.assertRaises(TypeError):
            self.policy.validate_transition(
                WorkflowStatus.PENDING,
                "in_progress",
            )

    def test_transition_mapping_is_immutable(self):
        with self.assertRaises(TypeError):
            self.policy._ALLOWED_TRANSITIONS[WorkflowStatus.PENDING] = frozenset()

        with self.assertRaises(AttributeError):
            self.policy._ALLOWED_TRANSITIONS[WorkflowStatus.PENDING].add(
                WorkflowStatus.COMPLETED
            )

    def test_rejects_same_status_transition(self):
        for status in WorkflowStatus:
            with self.subTest(status=status):
                self.assertFalse(self.policy.can_transition(status, status))
                with self.assertRaises(ValueError):
                    self.policy.validate_transition(status, status)


if __name__ == "__main__":
    unittest.main()
