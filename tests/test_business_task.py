"""Test the BusinessTask entity."""

import unittest
from datetime import timezone
from uuid import UUID

from app.tasks import BusinessTask, TaskStatus


class TestBusinessTask(unittest.TestCase):
    """Test task identity, metadata, and lifecycle transitions."""

    def setUp(self):
        """Create a fresh BusinessTask."""
        self.task = BusinessTask("  Create a content plan  ")

    def test_generates_permanent_uuid_v4(self):
        self.assertEqual(
            str(UUID(self.task.task_id, version=4)),
            self.task.task_id,
        )

    def test_normalizes_description(self):
        self.assertEqual(self.task.description, "Create a content plan")

    def test_defaults_to_pending_status(self):
        self.assertIs(self.task.status, TaskStatus.PENDING)

    def test_defaults_to_medium_priority(self):
        self.assertEqual(self.task.priority, 3)

    def test_accepts_valid_priority(self):
        task = BusinessTask("Create a plan", priority=1)
        self.assertEqual(task.priority, 1)

    def test_rejects_empty_description(self):
        with self.assertRaises(ValueError):
            BusinessTask(" ")

    def test_rejects_non_string_description(self):
        with self.assertRaises(ValueError):
            BusinessTask(123)

    def test_rejects_invalid_priority(self):
        for priority in (0, 6, -1, 1.5, True, "1"):
            with self.subTest(priority=priority):
                with self.assertRaises(ValueError):
                    BusinessTask("Create a plan", priority=priority)

    def test_preserves_supplied_task_id(self):
        task_id = "12345678-1234-4234-8234-123456789abc"
        task = BusinessTask("Create a plan", task_id=task_id)
        self.assertEqual(task.task_id, task_id)

    def test_normalizes_task_id(self):
        task_id = "12345678-1234-4234-8234-123456789ABC"
        task = BusinessTask("Create a plan", task_id=task_id)
        self.assertEqual(task.task_id, task_id.lower())

    def test_rejects_invalid_task_id(self):
        with self.assertRaises(ValueError):
            BusinessTask("Create a plan", task_id="invalid")

    def test_rejects_non_v4_task_id(self):
        with self.assertRaises(ValueError):
            BusinessTask(
                "Create a plan",
                task_id="00000000-0000-1000-8000-000000000000",
            )

    def test_timestamps_are_timezone_aware(self):
        self.assertIsNotNone(self.task.created_at.tzinfo)
        self.assertEqual(self.task.created_at.utcoffset().total_seconds(), 0)
        self.assertEqual(self.task.created_at.tzinfo, timezone.utc)

    def test_starts_pending_task(self):
        self.task.start()
        self.assertIs(self.task.status, TaskStatus.IN_PROGRESS)

    def test_completes_in_progress_task(self):
        self.task.start()
        self.task.complete("Plan generated")

        self.assertIs(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(self.task.result, "Plan generated")
        self.assertIsNone(self.task.error)

    def test_rejects_empty_result(self):
        self.task.start()

        with self.assertRaises(ValueError):
            self.task.complete(" ")

        self.assertIs(self.task.status, TaskStatus.IN_PROGRESS)

    def test_fails_in_progress_task(self):
        self.task.start()
        self.task.fail("Provider unavailable")

        self.assertIs(self.task.status, TaskStatus.FAILED)
        self.assertEqual(self.task.error, "Provider unavailable")
        self.assertIsNone(self.task.result)

    def test_rejects_empty_error(self):
        self.task.start()

        with self.assertRaises(ValueError):
            self.task.fail(" ")

        self.assertIs(self.task.status, TaskStatus.IN_PROGRESS)

    def test_cancels_pending_task(self):
        self.task.cancel()
        self.assertIs(self.task.status, TaskStatus.CANCELLED)

    def test_cancels_in_progress_task(self):
        self.task.start()
        self.task.cancel()
        self.assertIs(self.task.status, TaskStatus.CANCELLED)

    def test_rejects_start_from_invalid_status(self):
        self.task.start()

        with self.assertRaises(ValueError):
            self.task.start()

    def test_rejects_completion_from_invalid_status(self):
        with self.assertRaises(ValueError):
            self.task.complete("Result")

    def test_rejects_failure_from_invalid_status(self):
        with self.assertRaises(ValueError):
            self.task.fail("Error")

    def test_rejects_cancellation_of_terminal_task(self):
        self.task.start()
        self.task.complete("Done")

        with self.assertRaises(ValueError):
            self.task.cancel()

    def test_updates_timestamp_after_transition(self):
        original_timestamp = self.task.updated_at
        self.task.start()

        self.assertGreaterEqual(
            self.task.updated_at,
            original_timestamp,
        )


if __name__ == "__main__":
    unittest.main()
