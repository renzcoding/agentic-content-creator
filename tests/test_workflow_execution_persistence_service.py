"""Test application-level workflow execution persistence."""

import tempfile
import threading
import time
import unittest
from pathlib import Path

from app.application.workflow_checkpoint_snapshot_builder import (
    WorkflowCheckpointSnapshotBuilder,
)
from app.application.workflow_execution_persistence_service import (
    WorkflowExecutionPersistenceService,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_lifecycle_manager_factory import (
    WorkflowLifecycleManagerFactory,
)
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_stage_outcome import WorkflowStageOutcome
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus


class ExampleHandler(WorkflowStageHandler):
    def __init__(self, name, callback):
        self._name = name
        self._callback = callback

    @property
    def stage_name(self):
        return self._name

    def execute(self, context):
        return self._callback(context)


class TestWorkflowExecutionPersistenceService(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "workflow.db"
        self.repository = SQLiteWorkflowExecutionRepository(
            str(database_path)
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_service(self, handlers, maintenance_coordinator=None):
        orchestrator = WorkflowOrchestrator(
            handlers,
            lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
        )
        return WorkflowExecutionPersistenceService(
            workflow_orchestrator=orchestrator,
            workflow_execution_repository=self.repository,
            maintenance_coordinator=maintenance_coordinator,
        )

    def test_execution_waits_until_maintenance_lease_is_released(self):
        coordinator = WorkflowMaintenanceCoordinator()
        handler_started = threading.Event()
        execution_finished = threading.Event()
        service = self.create_service(
            [ExampleHandler("planning", lambda context: handler_started.set())],
            maintenance_coordinator=coordinator,
        )
        lease = coordinator.acquire_maintenance()
        worker = threading.Thread(
            target=lambda: (service.execute(), execution_finished.set())
        )
        worker.start()
        self.assertFalse(handler_started.wait(0.05))
        self.assertFalse(execution_finished.is_set())
        lease.release()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(handler_started.is_set())
        self.assertTrue(execution_finished.is_set())

    def test_maintenance_waits_until_workflow_persistence_finishes(self):
        coordinator = WorkflowMaintenanceCoordinator()
        handler_started = threading.Event()
        finish_handler = threading.Event()
        maintenance_acquired = threading.Event()
        context = WorkflowContext()
        service = self.create_service(
            [ExampleHandler(
                "planning",
                lambda current: (
                    handler_started.set(), finish_handler.wait(2)
                ),
            )],
            maintenance_coordinator=coordinator,
        )
        workflow_thread = threading.Thread(
            target=service.execute, args=(context,)
        )
        workflow_thread.start()
        self.assertTrue(handler_started.wait(1))
        observed_statuses = []

        def acquire_maintenance():
            with coordinator.acquire_maintenance(timeout=2):
                observed_statuses.append(
                    self.repository.get_by_id(context.workflow_id).status
                )
                maintenance_acquired.set()

        maintenance_thread = threading.Thread(target=acquire_maintenance)
        maintenance_thread.start()
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            with coordinator._condition:
                if coordinator._waiting_maintenance:
                    break
            time.sleep(0.005)
        else:
            self.fail("Maintenance did not enter the waiting state.")
        self.assertFalse(maintenance_acquired.is_set())
        finish_handler.set()
        workflow_thread.join(2)
        maintenance_thread.join(2)
        self.assertFalse(workflow_thread.is_alive())
        self.assertFalse(maintenance_thread.is_alive())
        self.assertTrue(maintenance_acquired.is_set())
        self.assertEqual(observed_statuses, [WorkflowStatus.COMPLETED])

    def test_rejects_invalid_maintenance_coordinator(self):
        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("planning", lambda context: None)],
            lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
        )
        with self.assertRaises(TypeError):
            WorkflowExecutionPersistenceService(
                workflow_orchestrator=orchestrator,
                workflow_execution_repository=self.repository,
                maintenance_coordinator=object(),
            )

    def test_rejects_invalid_snapshot_builder(self):
        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("planning", lambda context: None)],
            lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
        )
        with self.assertRaises(TypeError):
            WorkflowExecutionPersistenceService(
                workflow_orchestrator=orchestrator,
                workflow_execution_repository=self.repository,
                snapshot_builder=object(),
            )

    def test_persists_successful_workflow_and_stage(self):
        context = WorkflowContext(
            inputs={"topic": "AI"},
            metadata={"source": "integration-test"},
        )
        handler = ExampleHandler(
            "planning",
            lambda current: current.inputs["topic"],
        )
        service = self.create_service([handler])

        result = service.execute(context)

        execution = self.repository.get_by_id(context.workflow_id)
        attempts = self.repository.get_attempts(context.workflow_id)

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(result.workflow_id, context.workflow_id)
        self.assertEqual(result.stage_results[0].output, "AI")
        self.assertEqual(execution.status, WorkflowStatus.COMPLETED)
        self.assertEqual(execution.metadata, context.metadata)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0].attempt_number, 1)
        self.assertEqual(attempts[0].status, WorkflowStatus.COMPLETED)
        self.assertIsNotNone(attempts[0].finished_at)

        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].stage_name, "planning")
        self.assertEqual(records[0].stage_order, 1)
        self.assertEqual(records[0].status, WorkflowStageStatus.COMPLETED)
        self.assertIsNotNone(records[0].finished_at)
        self.assertEqual(records[0].error, None)

        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )
        latest_checkpoint = self.repository.get_latest_checkpoint(
            attempts[0].execution_id
        )
        self.assertEqual(len(checkpoints), 1)
        self.assertEqual(latest_checkpoint, checkpoints[0])
        self.assertEqual(checkpoints[0].execution_id, attempts[0].execution_id)
        self.assertEqual(checkpoints[0].stage_order, 1)
        self.assertEqual(checkpoints[0].stage_name, "planning")
        self.assertEqual(checkpoints[0].checkpoint_sequence, 1)
        self.assertEqual(
            checkpoints[0].payload,
            {
                "inputs": {"topic": "AI"},
                "artifacts": {},
                "metadata": {"source": "integration-test"},
            },
        )

    def test_persists_failed_workflow_and_stage(self):
        context = WorkflowContext()
        failure = RuntimeError("stage execution failed")

        def fail_stage(current):
            raise failure

        service = self.create_service([
            ExampleHandler("generation", fail_stage),
        ])

        result = service.execute(context)

        execution = self.repository.get_by_id(context.workflow_id)
        attempts = self.repository.get_attempts(context.workflow_id)

        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(execution.status, WorkflowStatus.FAILED)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0].status, WorkflowStatus.FAILED)
        self.assertEqual(attempts[0].error, result.error)
        self.assertIn("stage execution failed", attempts[0].error)

        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].status, WorkflowStageStatus.FAILED)
        self.assertEqual(records[0].error, "stage execution failed")
        self.assertIsNotNone(records[0].finished_at)
        self.assertEqual(
            self.repository.get_checkpoints(attempts[0].execution_id),
            [],
        )

    def test_persists_failed_stage_outcome(self):
        context = WorkflowContext()
        stage_error = "stage returned a failed outcome"

        service = self.create_service([
            ExampleHandler(
                "generation",
                lambda current: WorkflowStageOutcome(
                    status=WorkflowStageStatus.FAILED,
                    error=stage_error,
                ),
            ),
        ])

        result = service.execute(context)

        execution = self.repository.get_by_id(context.workflow_id)
        attempts = self.repository.get_attempts(context.workflow_id)

        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(execution.status, WorkflowStatus.FAILED)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0].status, WorkflowStatus.FAILED)
        self.assertEqual(attempts[0].error, result.error)
        self.assertIn(stage_error, attempts[0].error)

        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].status, WorkflowStageStatus.FAILED)
        self.assertEqual(records[0].error, stage_error)
        self.assertIsNotNone(records[0].finished_at)

    def test_each_service_invocation_uses_independent_observer_state(self):
        service = self.create_service([
            ExampleHandler("planning", lambda context: context.workflow_id),
        ])
        first_context = WorkflowContext()
        second_context = WorkflowContext()

        first_result = service.execute(first_context)
        second_result = service.execute(second_context)

        self.assertNotEqual(
            first_context.workflow_id,
            second_context.workflow_id,
        )
        self.assertEqual(first_result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(second_result.status, WorkflowStatus.COMPLETED)

        first_execution = self.repository.get_by_id(
            first_context.workflow_id
        )
        second_execution = self.repository.get_by_id(
            second_context.workflow_id
        )
        first_attempts = self.repository.get_attempts(
            first_context.workflow_id
        )
        second_attempts = self.repository.get_attempts(
            second_context.workflow_id
        )

        self.assertEqual(first_execution.status, WorkflowStatus.COMPLETED)
        self.assertEqual(second_execution.status, WorkflowStatus.COMPLETED)
        self.assertEqual(len(first_attempts), 1)
        self.assertEqual(len(second_attempts), 1)
        self.assertNotEqual(
            first_attempts[0].execution_id,
            second_attempts[0].execution_id,
        )

    def test_creates_context_when_none_is_provided(self):
        service = self.create_service([
            ExampleHandler("planning", lambda context: None),
        ])

        result = service.execute()

        execution = self.repository.get_by_id(result.workflow_id)
        attempts = self.repository.get_attempts(result.workflow_id)

        self.assertEqual(result.status, WorkflowStatus.COMPLETED)
        self.assertIsNotNone(execution)
        self.assertEqual(len(attempts), 1)

    def test_persistence_failure_prevents_stage_handler_execution(self):
        handler_calls = []

        def execute_stage(context):
            handler_calls.append(context.workflow_id)

        service = self.create_service([
            ExampleHandler("planning", execute_stage),
        ])
        failure = RuntimeError("stage persistence unavailable")

        def fail_save_stage_record(record):
            raise failure

        self.repository.save_stage_record = fail_save_stage_record

        with self.assertRaisesRegex(
            RuntimeError,
            "stage persistence unavailable",
        ) as raised:
            service.execute()

        self.assertIs(raised.exception, failure)
        self.assertEqual(handler_calls, [])

        executions = self.repository.list_all()
        self.assertEqual(len(executions), 1)
        self.assertEqual(
            executions[0].status,
            WorkflowStatus.IN_PROGRESS,
        )

        attempts = self.repository.get_attempts(
            executions[0].workflow_id
        )
        self.assertEqual(len(attempts), 1)
        self.assertEqual(
            attempts[0].status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertEqual(
            self.repository.get_stage_records(
                attempts[0].execution_id
            ),
            [],
        )

    def test_rejects_invalid_context(self):
        service = self.create_service([
            ExampleHandler("planning", lambda context: None),
        ])

        with self.assertRaises(TypeError):
            service.execute(object())

    def test_rejects_invalid_orchestrator_dependency(self):
        with self.assertRaises(TypeError):
            WorkflowExecutionPersistenceService(
                workflow_orchestrator=object(),
                workflow_execution_repository=self.repository,
            )

    def test_rejects_invalid_repository_dependency(self):
        orchestrator = WorkflowOrchestrator(
            [ExampleHandler("planning", lambda context: None)],
            lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
        )

        with self.assertRaises(TypeError):
            WorkflowExecutionPersistenceService(
                workflow_orchestrator=orchestrator,
                workflow_execution_repository=object(),
            )


if __name__ == "__main__":
    unittest.main()
