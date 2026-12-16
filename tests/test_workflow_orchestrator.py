import unittest
from datetime import datetime, timezone

from app.workflows.workflow_lifecycle_manager import WorkflowLifecycleManager

from app.workflows import (
    WorkflowContext,
    WorkflowLifecycleManagerFactory,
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


class RecordingWorkflowLifecycleManagerFactory(WorkflowLifecycleManagerFactory):
    def __init__(self):
        super().__init__()
        self.created_contexts = []
        self.created_managers = []

    def create(self, context):
        manager = super().create(context)
        self.created_contexts.append(context)
        self.created_managers.append(manager)
        return manager


class FailingWorkflowLifecycleManager(WorkflowLifecycleManager):
    def __init__(self, context, operation, error):
        super().__init__(context)
        self.operation = operation
        self.failure = error

    def start(self):
        if self.operation == "start":
            raise self.failure
        super().start()

    def complete(self):
        if self.operation == "complete":
            raise self.failure
        super().complete()

    def fail(self, error):
        if self.operation == "fail":
            raise self.failure
        super().fail(error)


class FailingWorkflowLifecycleManagerFactory(
    WorkflowLifecycleManagerFactory
):
    def __init__(self, operation, error):
        super().__init__()
        self.operation = operation
        self.failure = error
        self.manager = None

    def create(self, context):
        if self.operation == "create":
            raise self.failure

        self.manager = FailingWorkflowLifecycleManager(
            context,
            self.operation,
            self.failure,
        )
        return self.manager


class RecordingWorkflowExecutionObserver:
    def __init__(self):
        self.events = []

    def _record(self, event, *args):
        self.events.append((event, *args))

    def on_workflow_created(self, workflow_id, created_at):
        self._record("workflow_created", workflow_id, created_at)

    def on_workflow_started(self, workflow_id, started_at):
        self._record("workflow_started", workflow_id, started_at)

    def on_stage_started(self, stage_name, stage_order, started_at):
        self._record("stage_started", stage_name, stage_order, started_at)

    def on_stage_completed(self, stage_name, stage_order, finished_at):
        self._record("stage_completed", stage_name, stage_order, finished_at)

    def on_stage_failed(self, stage_name, stage_order, finished_at, error):
        self._record(
            "stage_failed",
            stage_name,
            stage_order,
            finished_at,
            error,
        )

    def on_workflow_completed(self, workflow_id, finished_at):
        self._record("workflow_completed", workflow_id, finished_at)

    def on_workflow_failed(self, workflow_id, finished_at, error):
        self._record(
            "workflow_failed",
            workflow_id,
            finished_at,
            error,
        )


class FailingWorkflowExecutionObserver(
    RecordingWorkflowExecutionObserver
):
    def __init__(self, failing_event, error):
        super().__init__()
        self.failing_event = failing_event
        self.failure = error

    def _record(self, event, *args):
        if event == self.failing_event:
            raise self.failure
        super()._record(event, *args)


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


    def test_lifecycle_factory_receives_exact_workflow_context(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        context = WorkflowContext()
        received_contexts = []
        handler = ExampleHandler(
            "planning",
            lambda current: received_contexts.append(current) or "done",
        )

        result = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        ).execute(context)

        self.assertIs(factory.created_contexts[0], context)
        self.assertIs(received_contexts[0], context)
        self.assertEqual(result.workflow_id, context.workflow_id)

    def test_lifecycle_manager_completes_successful_workflow(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("planning", lambda context: "done")],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute()
        manager = factory.created_managers[0]

        self.assertIs(result.status, WorkflowStatus.COMPLETED)
        self.assertIs(manager.status, WorkflowStatus.COMPLETED)
        self.assertIsNone(manager.error)

    def test_lifecycle_manager_fails_when_stage_raises_exception(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        handler = ExampleHandler(
            "planning",
            lambda context: (_ for _ in ()).throw(RuntimeError("Stage error")),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute()
        manager = factory.created_managers[0]

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertIs(manager.status, WorkflowStatus.FAILED)
        self.assertEqual(manager.error, result.error)

    def test_lifecycle_manager_fails_when_stage_returns_failed_outcome(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        handler = ExampleHandler(
            "planning",
            lambda context: WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error="Routing failed",
            ),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute()
        manager = factory.created_managers[0]

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertIs(manager.status, WorkflowStatus.FAILED)
        self.assertEqual(manager.error, result.error)

    def test_lifecycle_factory_creates_new_manager_for_each_execution(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("planning", lambda context: "done")],
            lifecycle_manager_factory=factory,
        )
        first_context = WorkflowContext()
        second_context = WorkflowContext()

        orchestrator.execute(first_context)
        orchestrator.execute(second_context)

        self.assertEqual(len(factory.created_managers), 2)
        self.assertIsNot(
            factory.created_managers[0],
            factory.created_managers[1],
        )
        self.assertIs(factory.created_contexts[0], first_context)
        self.assertIs(factory.created_contexts[1], second_context)

    def test_propagates_lifecycle_factory_creation_failure(self):
        error = RuntimeError("Factory failure")
        factory = FailingWorkflowLifecycleManagerFactory("create", error)
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda context: executions.append(context),
        )

        with self.assertRaises(RuntimeError) as raised:
            WorkflowOrchestrator(
                [handler],
                lifecycle_manager_factory=factory,
            ).execute()

        self.assertIs(raised.exception, error)
        self.assertEqual(executions, [])

    def test_propagates_lifecycle_start_failure_before_stage_execution(self):
        error = RuntimeError("Start failure")
        factory = FailingWorkflowLifecycleManagerFactory("start", error)
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda context: executions.append(context),
        )

        with self.assertRaises(RuntimeError) as raised:
            WorkflowOrchestrator(
                [handler],
                lifecycle_manager_factory=factory,
            ).execute()

        self.assertIs(raised.exception, error)
        self.assertEqual(executions, [])
        self.assertIs(factory.manager.status, WorkflowStatus.PENDING)

    def test_propagates_lifecycle_failure_recording_error(self):
        error = RuntimeError("Lifecycle failure recording failed")
        factory = FailingWorkflowLifecycleManagerFactory("fail", error)
        handler = ExampleHandler(
            "planning",
            lambda context: (_ for _ in ()).throw(RuntimeError("Stage error")),
        )

        with self.assertRaises(RuntimeError) as raised:
            WorkflowOrchestrator(
                [handler],
                lifecycle_manager_factory=factory,
            ).execute()

        self.assertIs(raised.exception, error)
        self.assertIs(factory.manager.status, WorkflowStatus.IN_PROGRESS)

    def test_propagates_lifecycle_completion_failure(self):
        error = RuntimeError("Completion failure")
        factory = FailingWorkflowLifecycleManagerFactory("complete", error)
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda context: executions.append(context) or "done",
        )

        with self.assertRaises(RuntimeError) as raised:
            WorkflowOrchestrator(
                [handler],
                lifecycle_manager_factory=factory,
            ).execute()

        self.assertIs(raised.exception, error)
        self.assertEqual(len(executions), 1)
        self.assertIs(factory.manager.status, WorkflowStatus.IN_PROGRESS)


    def test_observer_records_successful_workflow_lifecycle(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        observer = RecordingWorkflowExecutionObserver()
        context = WorkflowContext()
        orchestrator = WorkflowOrchestrator(
            [
                ExampleHandler("planning", lambda current: "plan"),
                ExampleHandler("generation", lambda current: "script"),
            ],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute(context, observer)

        self.assertIs(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(
            [event[0] for event in observer.events],
            [
                "workflow_created",
                "workflow_started",
                "stage_started",
                "stage_completed",
                "stage_started",
                "stage_completed",
                "workflow_completed",
            ],
        )
        self.assertEqual(
            observer.events[0][1],
            context.workflow_id,
        )
        self.assertEqual(
            observer.events[1][1],
            context.workflow_id,
        )
        self.assertEqual(
            observer.events[2][1:3],
            ("planning", 1),
        )
        self.assertEqual(
            observer.events[4][1:3],
            ("generation", 2),
        )
        self.assertEqual(
            observer.events[-1][1],
            context.workflow_id,
        )

        for event in observer.events:
            timestamp = event[-1] if event[0] != "stage_failed" else event[3]
            self.assertIsInstance(timestamp, datetime)
            self.assertIsNotNone(timestamp.tzinfo)
            self.assertIsNotNone(timestamp.utcoffset())

    def test_observer_records_stage_and_workflow_failure(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        observer = RecordingWorkflowExecutionObserver()
        context = WorkflowContext()

        def fail(current):
            raise RuntimeError("Stage error")

        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("execution", fail)],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute(context, observer)

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertEqual(
            [event[0] for event in observer.events],
            [
                "workflow_created",
                "workflow_started",
                "stage_started",
                "stage_failed",
                "workflow_failed",
            ],
        )

        stage_failure = observer.events[3]
        workflow_failure = observer.events[4]

        self.assertEqual(stage_failure[1:3], ("execution", 1))
        self.assertEqual(stage_failure[4], "Stage error")
        self.assertEqual(
            workflow_failure[1],
            context.workflow_id,
        )
        self.assertEqual(
            workflow_failure[3],
            "Stage 'execution' failed: Stage error",
        )
        self.assertLessEqual(
            stage_failure[3],
            workflow_failure[2],
        )
        self.assertIs(
            factory.created_managers[0].status,
            WorkflowStatus.FAILED,
        )

        for timestamp in (stage_failure[3], workflow_failure[2]):
            self.assertIsInstance(timestamp, datetime)
            self.assertIsNotNone(timestamp.tzinfo)
            self.assertIsNotNone(timestamp.utcoffset())


    def test_observer_records_failed_stage_outcome(self):
        factory = RecordingWorkflowLifecycleManagerFactory()
        observer = RecordingWorkflowExecutionObserver()
        handler = ExampleHandler(
            "execution",
            lambda current: WorkflowStageOutcome(
                status=WorkflowStageStatus.FAILED,
                error="Routing failed",
            ),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        result = orchestrator.execute(observer=observer)

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertEqual(
            [event[0] for event in observer.events],
            [
                "workflow_created",
                "workflow_started",
                "stage_started",
                "stage_failed",
                "workflow_failed",
            ],
        )
        self.assertEqual(observer.events[3][4], "Routing failed")
        self.assertEqual(
            observer.events[4][3],
            "Stage 'execution' failed: Routing failed",
        )

    def test_observer_requires_lifecycle_manager_factory(self):
        observer = RecordingWorkflowExecutionObserver()
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda current: executions.append(current),
        )

        with self.assertRaisesRegex(
            ValueError,
            "requires a configured lifecycle manager factory",
        ):
            WorkflowOrchestrator([handler]).execute(observer=observer)

        self.assertEqual(executions, [])
        self.assertEqual(observer.events, [])

    def test_rejects_invalid_observer(self):
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda current: executions.append(current),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=RecordingWorkflowLifecycleManagerFactory(),
        )

        with self.assertRaisesRegex(
            TypeError,
            "Observer must implement WorkflowExecutionObserver",
        ):
            orchestrator.execute(observer=object())

        self.assertEqual(executions, [])

    def test_propagates_observer_stage_completed_failure(self):
        error = RuntimeError("Observer stage-completed failure")
        observer = FailingWorkflowExecutionObserver("stage_completed", error)
        factory = RecordingWorkflowLifecycleManagerFactory()
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda current: executions.append(current),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        with self.assertRaises(RuntimeError) as raised:
            orchestrator.execute(observer=observer)

        self.assertIs(raised.exception, error)
        self.assertEqual(len(executions), 1)
        self.assertIs(
            factory.created_managers[0].status,
            WorkflowStatus.IN_PROGRESS,
        )

    def test_propagates_observer_workflow_completed_failure(self):
        error = RuntimeError("Observer workflow-completed failure")
        observer = FailingWorkflowExecutionObserver(
            "workflow_completed",
            error,
        )
        factory = RecordingWorkflowLifecycleManagerFactory()
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda current: executions.append(current),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        with self.assertRaises(RuntimeError) as raised:
            orchestrator.execute(observer=observer)

        self.assertIs(raised.exception, error)
        self.assertEqual(len(executions), 1)
        self.assertIs(
            factory.created_managers[0].status,
            WorkflowStatus.COMPLETED,
        )

    def test_propagates_observer_stage_started_failure(self):
        error = RuntimeError("Observer stage-start failure")
        observer = FailingWorkflowExecutionObserver("stage_started", error)
        factory = RecordingWorkflowLifecycleManagerFactory()
        executions = []
        handler = ExampleHandler(
            "planning",
            lambda current: executions.append(current),
        )
        orchestrator = WorkflowOrchestrator(
            [handler],
            lifecycle_manager_factory=factory,
        )

        with self.assertRaises(RuntimeError) as raised:
            orchestrator.execute(observer=observer)

        self.assertIs(raised.exception, error)
        self.assertEqual(executions, [])
        self.assertIs(
            factory.created_managers[0].status,
            WorkflowStatus.IN_PROGRESS,
        )


if __name__ == "__main__":
    unittest.main()
