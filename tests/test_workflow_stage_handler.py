"""Test the workflow stage handler contract."""

import unittest

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_stage_handler import WorkflowStageHandler


class TestWorkflowStageHandler(unittest.TestCase):
    def test_contract_cannot_be_instantiated_directly(self):
        with self.assertRaises(TypeError):
            WorkflowStageHandler()

    def test_concrete_handler_implements_contract(self):
        class ExampleHandler(WorkflowStageHandler):
            @property
            def stage_name(self) -> str:
                return "example"

            def execute(self, context: WorkflowContext) -> object | None:
                context.artifacts["result"] = "completed"
                return context.artifacts["result"]

        handler = ExampleHandler()
        context = WorkflowContext()

        self.assertEqual(handler.stage_name, "example")
        self.assertEqual(handler.execute(context), "completed")
        self.assertEqual(context.artifacts["result"], "completed")

    def test_handler_must_implement_stage_name(self):
        class MissingStageName(WorkflowStageHandler):
            def execute(self, context: WorkflowContext) -> object | None:
                return None

        with self.assertRaises(TypeError):
            MissingStageName()

    def test_handler_must_implement_execute(self):
        class MissingExecute(WorkflowStageHandler):
            @property
            def stage_name(self) -> str:
                return "example"

        with self.assertRaises(TypeError):
            MissingExecute()

    def test_handler_can_return_none(self):
        class EmptyHandler(WorkflowStageHandler):
            @property
            def stage_name(self) -> str:
                return "empty"

            def execute(self, context: WorkflowContext) -> object | None:
                return None

        self.assertIsNone(EmptyHandler().execute(WorkflowContext()))

    def test_handler_exception_is_not_suppressed(self):
        class FailingHandler(WorkflowStageHandler):
            @property
            def stage_name(self) -> str:
                return "failing"

            def execute(self, context: WorkflowContext) -> object | None:
                raise RuntimeError("Stage failed")

        with self.assertRaisesRegex(RuntimeError, "Stage failed"):
            FailingHandler().execute(WorkflowContext())


if __name__ == "__main__":
    unittest.main()
