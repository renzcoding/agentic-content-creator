"""Test task-backed workflow stage execution."""

import unittest
from unittest.mock import patch

from app.application.application_container import create_application_container
from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_execution_status import TaskExecutionStatus
from app.tasks.task_plan import TaskPlan
from app.workflows.task_backed_workflow_stage_handler import (
    TaskBackedWorkflowStageHandler,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_stage_status import WorkflowStageStatus


class TestTaskBackedWorkflowStageHandler(unittest.TestCase):
    def setUp(self):
        self.container = create_application_container()
        self.service = self.container.task_application_service
        self.handler = TaskBackedWorkflowStageHandler(self.service)
        self.context = WorkflowContext(
            inputs={
                "task_id": "task-1",
                "required_capability_ids": ["content_writing"],
            }
        )
        self.plan = TaskPlan(
            task_id="task-1",
            required_capability_ids=("content_writing",),
            candidates=(),
        )

    def test_rejects_invalid_application_service(self):
        with self.assertRaises(TypeError):
            TaskBackedWorkflowStageHandler(object())

    def test_exposes_stage_name(self):
        self.assertEqual(self.handler.stage_name, "task_execution")

    def test_rejects_invalid_context(self):
        with self.assertRaises(TypeError):
            self.handler.execute(object())

    def test_requires_task_id_input(self):
        context = WorkflowContext(
            inputs={"required_capability_ids": ["content_writing"]}
        )

        with self.assertRaisesRegex(KeyError, "task_id"):
            self.handler.execute(context)

    def test_requires_capability_ids_input(self):
        context = WorkflowContext(inputs={"task_id": "task-1"})

        with self.assertRaisesRegex(KeyError, "required_capability_ids"):
            self.handler.execute(context)

    def test_maps_completed_execution_and_stores_artifacts(self):
        result = TaskExecutionResult(
            task_id="task-1",
            agent_id="agent-1",
            status=TaskExecutionStatus.COMPLETED,
            result="Generated content",
            error=None,
        )

        with (
            patch.object(self.service, "plan_task", return_value=self.plan) as plan_task,
            patch.object(self.service, "execute_task", return_value=result) as execute_task,
        ):
            outcome = self.handler.execute(self.context)

        self.assertEqual(outcome.status, WorkflowStageStatus.COMPLETED)
        self.assertEqual(outcome.output, "Generated content")
        self.assertIs(self.context.artifacts["task_plan"], self.plan)
        self.assertIs(self.context.artifacts["task_execution_result"], result)
        plan_task.assert_called_once_with(
            task_id="task-1",
            required_capability_ids=["content_writing"],
        )
        execute_task.assert_called_once_with(
            task_id="task-1",
            plan=self.plan,
        )

    def test_maps_failed_execution(self):
        result = TaskExecutionResult(
            task_id="task-1",
            agent_id="agent-1",
            status=TaskExecutionStatus.FAILED,
            result=None,
            error="Agent execution failed.",
        )

        with (
            patch.object(self.service, "plan_task", return_value=self.plan),
            patch.object(self.service, "execute_task", return_value=result),
        ):
            outcome = self.handler.execute(self.context)

        self.assertEqual(outcome.status, WorkflowStageStatus.FAILED)
        self.assertEqual(outcome.error, "Agent execution failed.")
        self.assertIsNone(outcome.output)
        self.assertIs(self.context.artifacts["task_execution_result"], result)

    def test_maps_not_routed_execution(self):
        result = TaskExecutionResult(
            task_id="task-1",
            agent_id=None,
            status=TaskExecutionStatus.NOT_ROUTED,
            result=None,
            error=None,
        )

        with (
            patch.object(self.service, "plan_task", return_value=self.plan),
            patch.object(self.service, "execute_task", return_value=result),
        ):
            outcome = self.handler.execute(self.context)

        self.assertEqual(outcome.status, WorkflowStageStatus.FAILED)
        self.assertIn("could not be routed", outcome.error)
        self.assertIs(self.context.artifacts["task_execution_result"], result)

    def test_propagates_planning_errors(self):
        with patch.object(
            self.service,
            "plan_task",
            side_effect=LookupError("Task not registered."),
        ):
            with self.assertRaisesRegex(LookupError, "not registered"):
                self.handler.execute(self.context)

        self.assertNotIn("task_plan", self.context.artifacts)
        self.assertNotIn("task_execution_result", self.context.artifacts)

    def test_propagates_execution_errors(self):
        with (
            patch.object(self.service, "plan_task", return_value=self.plan),
            patch.object(
                self.service,
                "execute_task",
                side_effect=RuntimeError("Unexpected execution error."),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "Unexpected execution"):
                self.handler.execute(self.context)

        self.assertIs(self.context.artifacts["task_plan"], self.plan)
        self.assertNotIn("task_execution_result", self.context.artifacts)


if __name__ == "__main__":
    unittest.main()
