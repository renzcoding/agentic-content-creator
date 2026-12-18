"""Test application-level workflow database backup coordination."""

import threading
import unittest

from app.application.ports.workflow_database_backup_port import (
    WorkflowDatabaseBackupPort,
)
from app.application.workflow_database_backup_result import (
    WorkflowDatabaseBackupResult,
)
from app.application.workflow_database_backup_service import (
    WorkflowDatabaseBackupService,
)
from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)


class FakeBackupPort(WorkflowDatabaseBackupPort):
    """Record backup operations for application service tests."""

    def __init__(self):
        self.backup_calls = 0
        self.validate_calls = []
        self.restore_calls = []
        self.validation_result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.COMPLETED,
            operation="validate",
            artifact_path="backup",
            checksum="a" * 64,
        )
        self.backup_result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.COMPLETED,
            operation="backup",
            artifact_path="backup",
            checksum="a" * 64,
        )
        self.restore_result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation="restore",
            artifact_path="backup",
            error="Restore is not implemented.",
        )
        self.raise_on_validate = None
        self.raise_on_backup = None

    def backup(self):
        self.backup_calls += 1
        if self.raise_on_backup:
            raise self.raise_on_backup
        return self.backup_result

    def validate(self, artifact_path):
        self.validate_calls.append(artifact_path)
        if self.raise_on_validate:
            raise self.raise_on_validate
        return self.validation_result

    def restore(self, artifact_path, authorization):
        authorization.assert_active()
        self.restore_calls.append((artifact_path, authorization))
        return self.restore_result


class TestWorkflowDatabaseBackupService(unittest.TestCase):
    def setUp(self):
        self.coordinator = WorkflowMaintenanceCoordinator()
        self.port = FakeBackupPort()
        self.service = WorkflowDatabaseBackupService(
            backup_port=self.port,
            maintenance_coordinator=self.coordinator,
        )

    def test_backup_delegates_to_infrastructure_port(self):
        result = self.service.backup()

        self.assertIs(result, self.port.backup_result)
        self.assertEqual(self.port.backup_calls, 1)

    def test_backup_exception_becomes_failed_result(self):
        self.port.raise_on_backup = RuntimeError("Backup unavailable.")

        result = self.service.backup()

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.operation, "backup")
        self.assertIn("Backup unavailable", result.error)

    def test_validate_delegates_to_infrastructure_port(self):
        result = self.service.validate("backup")

        self.assertIs(result, self.port.validation_result)
        self.assertEqual(self.port.validate_calls, ["backup"])

    def test_restore_requires_explicit_confirmation(self):
        result = self.service.restore("backup", confirmed=False)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.operation, "restore")
        self.assertIn("confirmation", result.error.lower())
        self.assertEqual(self.port.validate_calls, [])
        self.assertEqual(self.port.restore_calls, [])

    def test_restore_rejects_truthy_non_boolean_confirmation(self):
        result = self.service.restore("backup", confirmed=1)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(self.port.validate_calls, [])
        self.assertEqual(self.port.restore_calls, [])

    def test_restore_validates_before_calling_adapter(self):
        result = self.service.restore("backup", confirmed=True)

        self.assertEqual(self.port.validate_calls, ["backup"])
        self.assertEqual(len(self.port.restore_calls), 1)
        self.assertIs(result, self.port.restore_result)

    def test_restore_does_not_call_adapter_when_validation_fails(self):
        self.port.validation_result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation="validate",
            artifact_path="backup",
            error="Checksum mismatch.",
        )

        result = self.service.restore("backup", confirmed=True)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.operation, "restore")
        self.assertIn("Checksum mismatch", result.error)
        self.assertEqual(self.port.restore_calls, [])

    def test_restore_waits_for_active_workflow(self):
        workflow_started = threading.Event()
        finish_workflow = threading.Event()
        restore_finished = threading.Event()
        results = []

        def run_workflow():
            with self.coordinator.workflow_execution():
                workflow_started.set()
                finish_workflow.wait(2)

        def run_restore():
            results.append(
                self.service.restore(
                    "backup",
                    confirmed=True,
                    maintenance_timeout=2,
                )
            )
            restore_finished.set()

        workflow_thread = threading.Thread(target=run_workflow)
        restore_thread = threading.Thread(target=run_restore)

        workflow_thread.start()
        self.assertTrue(workflow_started.wait(1))
        restore_thread.start()

        self.assertFalse(restore_finished.wait(0.05))
        self.assertEqual(self.port.restore_calls, [])

        finish_workflow.set()
        workflow_thread.join(2)
        restore_thread.join(2)

        self.assertFalse(workflow_thread.is_alive())
        self.assertFalse(restore_thread.is_alive())
        self.assertTrue(restore_finished.is_set())
        self.assertEqual(len(results), 1)
        self.assertEqual(len(self.port.restore_calls), 1)

    def test_restore_timeout_returns_failed_result(self):
        with self.coordinator.workflow_execution():
            result = self.service.restore(
                "backup",
                confirmed=True,
                maintenance_timeout=0,
            )

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.operation, "restore")
        self.assertIn("timed out", result.error.lower())
        self.assertEqual(self.port.restore_calls, [])

    def test_restore_validation_exception_does_not_call_adapter(self):
        self.port.raise_on_validate = RuntimeError("Validation unavailable.")

        result = self.service.restore("backup", confirmed=True)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("Validation unavailable", result.error)
        self.assertEqual(self.port.restore_calls, [])

    def test_restore_releases_maintenance_after_adapter_exception(self):
        class RaisingPort(FakeBackupPort):
            def restore(self, artifact_path, authorization):
                authorization.assert_active()
                raise RuntimeError("Restore adapter failed.")

        port = RaisingPort()
        service = WorkflowDatabaseBackupService(port, self.coordinator)

        result = service.restore("backup", confirmed=True)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("Restore adapter failed", result.error)

        with self.coordinator.acquire_maintenance(timeout=0):
            pass

    def test_invalid_dependencies_are_rejected(self):
        with self.assertRaises(TypeError):
            WorkflowDatabaseBackupService(object(), self.coordinator)

        with self.assertRaises(TypeError):
            WorkflowDatabaseBackupService(self.port, object())

    def test_invalid_artifact_path_is_rejected(self):
        result = self.service.restore("", confirmed=True)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(self.port.validate_calls, [])
        self.assertEqual(self.port.restore_calls, [])


class CapturingObservabilityLogger:
    def __init__(self):
        self.events = []

    def log_event(self, event, fields=None):
        self.events.append((event, dict(fields or {})))


class FailingObservabilityLogger:
    def log_event(self, event, fields=None):
        raise RuntimeError("Telemetry unavailable.")


class TestWorkflowDatabaseBackupObservability(unittest.TestCase):
    def setUp(self):
        self.coordinator = WorkflowMaintenanceCoordinator()
        self.port = FakeBackupPort()
        self.logger = CapturingObservabilityLogger()
        self.service = WorkflowDatabaseBackupService(
            self.port,
            self.coordinator,
            observability_logger=self.logger,
        )

    def test_backup_emits_start_and_completed_events(self):
        result = self.service.backup()

        self.assertIs(result, self.port.backup_result)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.backup.started",
                "workflow_database.backup.completed",
            ],
        )
        terminal = self.logger.events[-1][1]
        self.assertEqual(terminal["status"], "completed")
        self.assertGreaterEqual(terminal["duration_ms"], 0)

    def test_validation_emits_start_and_terminal_events(self):
        result = self.service.validate("sensitive/path/backup.db")

        self.assertIs(result, self.port.validation_result)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.validate.started",
                "workflow_database.validate.completed",
            ],
        )
        self.assertNotIn(
            "artifact_path",
            self.logger.events[-1][1],
        )

    def test_invalid_validation_input_still_emits_terminal_event(self):
        result = self.service.validate("")

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.validate.started",
                "workflow_database.validate.failed",
            ],
        )

    def test_restore_without_confirmation_emits_terminal_event(self):
        result = self.service.restore("backup", confirmed=False)

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.restore.started",
                "workflow_database.restore.failed",
            ],
        )
        self.assertEqual(
            self.logger.events[-1][1]["error_type"],
            "OperationFailed",
        )

    def test_restore_emits_events_after_successful_validation(self):
        result = self.service.restore("backup", confirmed=True)

        self.assertIs(result, self.port.restore_result)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.restore.started",
                "workflow_database.restore.failed",
            ],
        )
        self.assertEqual(self.port.validate_calls, ["backup"])
        self.assertEqual(len(self.port.restore_calls), 1)

    def test_failed_backup_result_emits_failed_terminal_event(self):
        self.port.backup_result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation="backup",
            error="Sensitive internal failure detail.",
        )

        result = self.service.backup()

        self.assertIs(result.status, WorkflowDatabaseBackupStatus.FAILED)
        event, fields = self.logger.events[-1]
        self.assertEqual(event, "workflow_database.backup.failed")
        self.assertEqual(fields["error_type"], "OperationFailed")
        self.assertNotIn("Sensitive internal failure detail.", str(fields))

    def test_telemetry_failure_does_not_change_backup_result(self):
        service = WorkflowDatabaseBackupService(
            self.port,
            self.coordinator,
            observability_logger=FailingObservabilityLogger(),
        )

        result = service.backup()

        self.assertIs(result, self.port.backup_result)
        self.assertEqual(self.port.backup_calls, 1)

    def test_monotonic_clock_failure_does_not_change_backup_result(self):
        def failing_clock():
            raise RuntimeError("Clock unavailable.")

        service = WorkflowDatabaseBackupService(
            self.port,
            self.coordinator,
            observability_logger=self.logger,
            monotonic_clock=failing_clock,
        )

        result = service.backup()

        self.assertIs(result, self.port.backup_result)
        self.assertEqual(
            [event for event, _ in self.logger.events],
            [
                "workflow_database.backup.started",
                "workflow_database.backup.completed",
            ],
        )
        self.assertNotIn("duration_ms", self.logger.events[-1][1])

    def test_utc_clock_failure_does_not_change_backup_result(self):
        def failing_clock():
            raise RuntimeError("UTC clock unavailable.")

        service = WorkflowDatabaseBackupService(
            self.port,
            self.coordinator,
            observability_logger=self.logger,
            utc_clock=failing_clock,
        )

        result = service.backup()

        self.assertIs(result, self.port.backup_result)
        self.assertEqual(len(self.logger.events), 2)
        self.assertNotIn("timestamp", self.logger.events[0][1])
        self.assertNotIn("timestamp", self.logger.events[1][1])

    def test_restore_telemetry_does_not_interfere_with_maintenance_lease(self):
        service = WorkflowDatabaseBackupService(
            self.port,
            self.coordinator,
            observability_logger=FailingObservabilityLogger(),
        )

        result = service.restore("backup", confirmed=True)

        self.assertIs(result, self.port.restore_result)
        with self.coordinator.acquire_maintenance(timeout=0):
            pass


if __name__ == "__main__":
    unittest.main()
