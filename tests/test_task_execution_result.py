"""Test task execution result models."""

import unittest
from dataclasses import FrozenInstanceError

from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_execution_status import TaskExecutionStatus


class TestTaskExecutionResult(unittest.TestCase):
    """Test TaskExecutionResult validation and behavior."""

    def test_create_not_routed_result(self):
        execution_result = TaskExecutionResult(
            task_id="task-001",
            agent_id=None,
            status=TaskExecutionStatus.NOT_ROUTED,
        )

        self.assertEqual(execution_result.task_id, "task-001")
        self.assertIsNone(execution_result.agent_id)
        self.assertIs(
            execution_result.status,
            TaskExecutionStatus.NOT_ROUTED,
        )
        self.assertIsNone(execution_result.result)
        self.assertIsNone(execution_result.error)
        self.assertFalse(execution_result.is_routed)
        self.assertFalse(execution_result.is_successful)

    def test_create_completed_result(self):
        execution_result = TaskExecutionResult(
            task_id="task-001",
            agent_id="agent-001",
            status=TaskExecutionStatus.COMPLETED,
            result="Task completed.",
        )

        self.assertTrue(execution_result.is_routed)
        self.assertTrue(execution_result.is_successful)
        self.assertEqual(execution_result.result, "Task completed.")
        self.assertIsNone(execution_result.error)

    def test_create_failed_result(self):
        execution_result = TaskExecutionResult(
            task_id="task-001",
            agent_id="agent-001",
            status=TaskExecutionStatus.FAILED,
            error="Agent execution failed.",
        )

        self.assertTrue(execution_result.is_routed)
        self.assertFalse(execution_result.is_successful)
        self.assertIsNone(execution_result.result)
        self.assertEqual(
            execution_result.error,
            "Agent execution failed.",
        )

    def test_reject_non_string_task_id(self):
        with self.assertRaises(TypeError):
            TaskExecutionResult(
                task_id=123,
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
            )

    def test_reject_empty_task_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="",
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
            )

    def test_reject_whitespace_task_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="   ",
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
            )

    def test_reject_invalid_agent_id_type(self):
        with self.assertRaises(TypeError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id=123,
                status=TaskExecutionStatus.COMPLETED,
                result="Done.",
            )

    def test_reject_empty_agent_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="",
                status=TaskExecutionStatus.COMPLETED,
                result="Done.",
            )

    def test_reject_invalid_status_type(self):
        with self.assertRaises(TypeError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id=None,
                status="not_routed",
            )

    def test_reject_non_string_result(self):
        with self.assertRaises(TypeError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.COMPLETED,
                result=123,
            )

    def test_reject_empty_result(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.COMPLETED,
                result="   ",
            )

    def test_reject_non_string_error(self):
        with self.assertRaises(TypeError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.FAILED,
                error=123,
            )

    def test_reject_empty_error(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.FAILED,
                error="   ",
            )

    def test_not_routed_result_rejects_agent_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.NOT_ROUTED,
            )

    def test_not_routed_result_rejects_result(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id=None,
                status=TaskExecutionStatus.NOT_ROUTED,
                result="Unexpected result.",
            )

    def test_completed_result_requires_agent_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id=None,
                status=TaskExecutionStatus.COMPLETED,
                result="Done.",
            )

    def test_completed_result_requires_result(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.COMPLETED,
            )

    def test_completed_result_rejects_error(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.COMPLETED,
                result="Done.",
                error="Unexpected error.",
            )

    def test_failed_result_requires_agent_id(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id=None,
                status=TaskExecutionStatus.FAILED,
                error="Execution failed.",
            )

    def test_failed_result_requires_error(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.FAILED,
            )

    def test_failed_result_rejects_result(self):
        with self.assertRaises(ValueError):
            TaskExecutionResult(
                task_id="task-001",
                agent_id="agent-001",
                status=TaskExecutionStatus.FAILED,
                result="Unexpected result.",
                error="Execution failed.",
            )

    def test_result_is_immutable(self):
        execution_result = TaskExecutionResult(
            task_id="task-001",
            agent_id="agent-001",
            status=TaskExecutionStatus.COMPLETED,
            result="Done.",
        )

        with self.assertRaises(FrozenInstanceError):
            execution_result.status = TaskExecutionStatus.FAILED


if __name__ == "__main__":
    unittest.main()
