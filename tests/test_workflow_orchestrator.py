import unittest

from app.workflows import (
    WorkflowContext,
    WorkflowOrchestrator,
    WorkflowStageHandler,
    WorkflowStageOutcome,
    WorkflowStageStatus,
    WorkflowStatus,
)


class ExampleHandler(WorkflowStageHandler):
    def __init__(self, name, callback):
        self._name = name
        self._callback = callback

    @property
    def stage_name(self):
        return self._name

    def execute(self, context):
        return self._callback(context)


class TestWorkflowOrchestrator(unittest.TestCase):
    def test_rejects_non_iterable_handlers(self):
        with self.assertRaises(TypeError):
            WorkflowOrchestrator(None)

    def test_rejects_string_as_handler_collection(self):
        with self.assertRaises(TypeError):
            WorkflowOrchestrator("invalid")

    def test_rejects_empty_handler_collection(self):
        with self.assertRaises(ValueError):
            WorkflowOrchestrator([])

    def test_rejects_invalid_handler(self):
        with self.assertRaises(TypeError):
            WorkflowOrchestrator([object()])

    def test_rejects_empty_stage_name(self):
        handler = ExampleHandler(" ", lambda context: None)

        with self.assertRaises(ValueError):
            WorkflowOrchestrator([handler])

    def test_rejects_non_string_stage_name(self):
        handler = ExampleHandler(123, lambda context: None)

        with self.assertRaises(TypeError):
            WorkflowOrchestrator([handler])

    def test_rejects_duplicate_stage_names(self):
        handlers = [
            ExampleHandler("planning", lambda context: None),
            ExampleHandler("planning", lambda context: None),
        ]

        with self.assertRaises(ValueError):
            WorkflowOrchestrator(handlers)

    def test_executes_stages_in_registration_order(self):
        execution_order = []

        handlers = [
            ExampleHandler(
                "planning",
                lambda context: execution_order.append("planning"),
            ),
            ExampleHandler(
                "generation",
                lambda context: execution_order.append("generation"),
            ),
        ]

        result = WorkflowOrchestrator(handlers).execute()

        self.assertEqual(
            execution_order,
            ["planning", "generation"],
        )
        self.assertEqual(result.status, WorkflowStatus.COMPLETED)

    def test_uses_one_shared_context_across_stages(self):
        def planning(context):
            context.artifacts["plan"] = {"topic": "AI"}
            return context.artifacts["plan"]

        def generation(context):
            return context.artifacts["plan"]["topic"]

        orchestrator = WorkflowOrchestrator([
            ExampleHandler("planning", planning),
            ExampleHandler("generation", generation),
        ])

        result = orchestrator.execute()

        self.assertEqual(
            result.stage_results[1].output,
            "AI",
        )

    def test_accepts_caller_provided_context(self):
        context = WorkflowContext(inputs={"topic": "AI"})
        handler = ExampleHandler(
            "planning",
            lambda current: current.inputs["topic"],
        )

        result = WorkflowOrchestrator([handler]).execute(context)

        self.assertEqual(result.workflow_id, context.workflow_id)
        self.assertEqual(result.stage_results[0].output, "AI")

    def test_creates_context_when_not_provided(self):
        handler = ExampleHandler("planning", lambda context: None)

        result = WorkflowOrchestrator([handler]).execute()

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertTrue(result.workflow_id)

    def test_rejects_invalid_context(self):
        handler = ExampleHandler("planning", lambda context: None)

        with self.assertRaises(TypeError):
            WorkflowOrchestrator([handler]).execute({})

    def test_records_completed_stage_results(self):
        handlers = [
            ExampleHandler("planning", lambda context: {"topic": "AI"}),
            ExampleHandler("generation", lambda context: "Generated"),
        ]

        result = WorkflowOrchestrator(handlers).execute()

        self.assertEqual(len(result.stage_results), 2)
        self.assertEqual(
            [item.status for item in result.stage_results],
            [
                WorkflowStageStatus.COMPLETED,
                WorkflowStageStatus.COMPLETED,
            ],
        )
        self.assertEqual(
            [item.stage_name for item in result.stage_results],
            ["planning", "generation"],
        )

    def test_accepts_none_stage_output(self):
        handler = ExampleHandler("planning", lambda context: None)

        result = WorkflowOrchestrator([handler]).execute()

        self.assertIsNone(result.stage_results[0].output)
        self.assertEqual(result.status, WorkflowStatus.COMPLETED)

    def test_stops_execution_after_stage_failure(self):
        execution_order = []

        def fail(context):
            execution_order.append("failing")
            raise RuntimeError("Stage execution failed")

        handlers = [
            ExampleHandler(
                "planning",
                lambda context: execution_order.append("planning"),
            ),
            ExampleHandler("generation", fail),
            ExampleHandler(
                "publishing",
                lambda context: execution_order.append("publishing"),
            ),
        ]

        result = WorkflowOrchestrator(handlers).execute()

        self.assertEqual(execution_order, ["planning", "failing"])
        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(len(result.stage_results), 2)
        self.assertEqual(
            result.stage_results[-1].status,
            WorkflowStageStatus.FAILED,
        )
        self.assertEqual(
            result.stage_results[-1].error,
            "Stage execution failed",
        )
        self.assertIn("generation", result.error)

    def test_uses_exception_type_when_error_message_is_empty(self):
        handler = ExampleHandler(
            "planning",
            lambda context: (_ for _ in ()).throw(RuntimeError()),
        )

        result = WorkflowOrchestrator([handler]).execute()

        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(
            result.stage_results[0].error,
            "RuntimeError",
        )

    def test_accepts_completed_stage_outcome(self):
        output = {"task_id": "task-123"}
        handler = ExampleHandler(
            "planning",
            lambda context: WorkflowStageOutcome(
                status=WorkflowStageStatus.COMPLETED,
                output=output,
            ),
        )

        result = WorkflowOrchestrator([handler]).execute()

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(
            result.stage_results[0].status,
            WorkflowStageStatus.COMPLETED,
        )
        self.assertEqual(result.stage_results[0].output, output)
        self.assertIsNone(result.stage_results[0].error)

    def test_accepts_completed_stage_outcome_with_none_output(self):
        handler = ExampleHandler(
            "planning",
            lambda context: WorkflowStageOutcome(
                status=WorkflowStageStatus.COMPLETED,
            ),
        )

        result = WorkflowOrchestrator([handler]).execute()

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertIsNone(result.stage_results[0].output)

    def test_failed_stage_outcome_stops_subsequent_stages(self):
        execution_order = []

        handlers = [
            ExampleHandler(
                "planning",
                lambda context: execution_order.append("planning"),
            ),
            ExampleHandler(
                "execution",
                lambda context: WorkflowStageOutcome(
                    status=WorkflowStageStatus.FAILED,
                    error="No Agent was routed.",
                ),
            ),
            ExampleHandler(
                "publishing",
                lambda context: execution_order.append("publishing"),
            ),
        ]

        context = WorkflowContext()
        result = WorkflowOrchestrator(handlers).execute(context)

        self.assertEqual(execution_order, ["planning"])
        self.assertEqual(result.workflow_id, context.workflow_id)
        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(len(result.stage_results), 2)
        self.assertEqual(
            result.stage_results[-1].status,
            WorkflowStageStatus.FAILED,
        )
        self.assertEqual(
            result.stage_results[-1].error,
            "No Agent was routed.",
        )
        self.assertIsNone(result.stage_results[-1].output)
        self.assertEqual(
            result.error,
            "Stage 'execution' failed: No Agent was routed.",
        )

    def test_does_not_swallow_base_exceptions(self):
        handler = ExampleHandler(
            "planning",
            lambda context: (_ for _ in ()).throw(KeyboardInterrupt()),
        )

        with self.assertRaises(KeyboardInterrupt):
            WorkflowOrchestrator([handler]).execute()

    def test_snapshots_stage_names_during_initialization(self):
        handler = ExampleHandler(" planning ", lambda context: "done")
        orchestrator = WorkflowOrchestrator([handler])
        handler._name = "renamed"

        result = orchestrator.execute()

        self.assertEqual(
            result.stage_results[0].stage_name,
            "planning",
        )

    def test_snapshots_handler_collection(self):
        handlers = [
            ExampleHandler("planning", lambda context: "done")
        ]
        orchestrator = WorkflowOrchestrator(handlers)
        handlers.clear()

        result = orchestrator.execute()

        self.assertEqual(len(result.stage_results), 1)


if __name__ == "__main__":
    unittest.main()
