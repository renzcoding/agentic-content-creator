"""Test TaskRegistry behavior."""

import unittest

from app.tasks.business_task import BusinessTask
from app.tasks.task_registry import TaskRegistry


class TestTaskRegistry(unittest.TestCase):
    """Test task registration and lookup."""

    def setUp(self) -> None:
        """Create a registry and sample task."""
        self.registry = TaskRegistry()
        self.task = BusinessTask("Prepare a business report")

    def test_registers_task(self):
        self.registry.register(self.task)

        self.assertIs(
            self.registry.get(self.task.task_id),
            self.task,
        )

    def test_rejects_non_business_task(self):
        with self.assertRaises(TypeError):
            self.registry.register("not a task")

    def test_rejects_duplicate_task_id(self):
        self.registry.register(self.task)
        duplicate = BusinessTask(
            "Another task",
            task_id=self.task.task_id,
        )

        with self.assertRaises(ValueError):
            self.registry.register(duplicate)

    def test_get_returns_none_for_unknown_id(self):
        self.assertIsNone(
            self.registry.get("00000000-0000-4000-8000-000000000000")
        )

    def test_get_normalizes_task_id(self):
        self.registry.register(self.task)

        self.assertIs(
            self.registry.get(f" {self.task.task_id} "),
            self.task,
        )

    def test_rejects_non_string_task_id(self):
        with self.assertRaises(TypeError):
            self.registry.get(None)

    def test_rejects_empty_task_id(self):
        with self.assertRaises(ValueError):
            self.registry.get(" ")

    def test_unregister_returns_task(self):
        self.registry.register(self.task)

        removed = self.registry.unregister(self.task.task_id)

        self.assertIs(removed, self.task)
        self.assertIsNone(self.registry.get(self.task.task_id))

    def test_unregister_unknown_id_returns_none(self):
        self.assertIsNone(
            self.registry.unregister(
                "00000000-0000-4000-8000-000000000000"
            )
        )

    def test_list_tasks_returns_registration_order(self):
        second = BusinessTask("Review business report")
        self.registry.register(self.task)
        self.registry.register(second)

        self.assertEqual(
            self.registry.list_tasks(),
            [self.task, second],
        )

    def test_list_tasks_returns_new_list(self):
        self.registry.register(self.task)

        tasks = self.registry.list_tasks()
        tasks.clear()

        self.assertIs(
            self.registry.get(self.task.task_id),
            self.task,
        )


if __name__ == "__main__":
    unittest.main()
