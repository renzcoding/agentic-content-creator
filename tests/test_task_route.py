"""Test immutable task routing result models."""

import unittest
from dataclasses import FrozenInstanceError

from app.tasks.task_route import TaskRoute


class TestTaskRoute(unittest.TestCase):
    """Test TaskRoute validation and behavior."""

    def test_creates_routed_result(self):
        route = TaskRoute(task_id="task-001", agent_id="agent-001")

        self.assertEqual(route.task_id, "task-001")
        self.assertEqual(route.agent_id, "agent-001")
        self.assertTrue(route.is_routed)

    def test_creates_unrouted_result(self):
        route = TaskRoute(task_id="task-001", agent_id=None)

        self.assertEqual(route.task_id, "task-001")
        self.assertIsNone(route.agent_id)
        self.assertFalse(route.is_routed)

    def test_rejects_non_string_task_id(self):
        with self.assertRaises(TypeError):
            TaskRoute(task_id=123, agent_id=None)

    def test_rejects_empty_task_id(self):
        with self.assertRaises(ValueError):
            TaskRoute(task_id="", agent_id=None)

    def test_rejects_whitespace_task_id(self):
        with self.assertRaises(ValueError):
            TaskRoute(task_id="   ", agent_id=None)

    def test_rejects_non_string_agent_id(self):
        with self.assertRaises(TypeError):
            TaskRoute(task_id="task-001", agent_id=123)

    def test_rejects_empty_agent_id(self):
        with self.assertRaises(ValueError):
            TaskRoute(task_id="task-001", agent_id="")

    def test_rejects_whitespace_agent_id(self):
        with self.assertRaises(ValueError):
            TaskRoute(task_id="task-001", agent_id="   ")

    def test_is_immutable(self):
        route = TaskRoute(task_id="task-001", agent_id="agent-001")

        with self.assertRaises(FrozenInstanceError):
            route.agent_id = "agent-002"


if __name__ == "__main__":
    unittest.main()
