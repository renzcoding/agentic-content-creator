"""Test workflow admission and maintenance coordination."""

import threading
import time
import unittest

from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)


class TestWorkflowMaintenanceCoordinator(unittest.TestCase):
    def setUp(self):
        self.coordinator = WorkflowMaintenanceCoordinator()

    def test_workflow_execution_scope_is_released_after_completion(self):
        with self.coordinator.workflow_execution():
            with self.assertRaises(TimeoutError):
                self.coordinator.acquire_maintenance(timeout=0)

        with self.coordinator.acquire_maintenance(timeout=0):
            pass

    def test_maintenance_waits_for_active_workflow(self):
        workflow_started = threading.Event()
        finish_workflow = threading.Event()
        maintenance_acquired = threading.Event()

        def run_workflow():
            with self.coordinator.workflow_execution():
                workflow_started.set()
                finish_workflow.wait(2)

        def run_maintenance():
            with self.coordinator.acquire_maintenance(timeout=2):
                maintenance_acquired.set()

        workflow_thread = threading.Thread(target=run_workflow)
        maintenance_thread = threading.Thread(target=run_maintenance)

        workflow_thread.start()
        self.assertTrue(workflow_started.wait(1))

        maintenance_thread.start()
        self.assertFalse(maintenance_acquired.wait(0.05))

        finish_workflow.set()
        workflow_thread.join(2)
        maintenance_thread.join(2)

        self.assertFalse(workflow_thread.is_alive())
        self.assertFalse(maintenance_thread.is_alive())
        self.assertTrue(maintenance_acquired.is_set())

    def test_new_workflows_wait_behind_pending_maintenance(self):
        workflow_started = threading.Event()
        finish_workflow = threading.Event()
        maintenance_started = threading.Event()
        finish_maintenance = threading.Event()
        second_workflow_started = threading.Event()

        def first_workflow():
            with self.coordinator.workflow_execution():
                workflow_started.set()
                finish_workflow.wait(2)

        def maintenance():
            with self.coordinator.acquire_maintenance(timeout=2):
                maintenance_started.set()
                finish_maintenance.wait(2)

        def second_workflow():
            with self.coordinator.workflow_execution(timeout=2):
                second_workflow_started.set()

        first_thread = threading.Thread(target=first_workflow)
        maintenance_thread = threading.Thread(target=maintenance)
        second_thread = threading.Thread(target=second_workflow)

        first_thread.start()
        self.assertTrue(workflow_started.wait(1))

        maintenance_thread.start()

        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            with self.coordinator._condition:
                if self.coordinator._waiting_maintenance:
                    break
            time.sleep(0.005)
        else:
            self.fail("Maintenance did not enter the waiting state.")

        second_thread.start()
        self.assertFalse(second_workflow_started.wait(0.05))

        finish_workflow.set()
        self.assertTrue(maintenance_started.wait(1))
        self.assertFalse(second_workflow_started.is_set())

        finish_maintenance.set()

        first_thread.join(2)
        maintenance_thread.join(2)
        second_thread.join(2)

        self.assertFalse(first_thread.is_alive())
        self.assertFalse(maintenance_thread.is_alive())
        self.assertFalse(second_thread.is_alive())
        self.assertTrue(second_workflow_started.is_set())

    def test_workflow_admission_times_out_during_maintenance(self):
        with self.coordinator.acquire_maintenance():
            with self.assertRaises(TimeoutError):
                with self.coordinator.workflow_execution(timeout=0):
                    pass

    def test_maintenance_times_out_while_workflow_is_active(self):
        with self.coordinator.workflow_execution():
            with self.assertRaises(TimeoutError):
                self.coordinator.acquire_maintenance(timeout=0)

    def test_multiple_maintenance_leases_are_exclusive(self):
        first_lease = self.coordinator.acquire_maintenance()

        with self.assertRaises(TimeoutError):
            self.coordinator.acquire_maintenance(timeout=0)

        first_lease.release()

        with self.coordinator.acquire_maintenance(timeout=0):
            pass

    def test_workflow_scope_is_released_after_exception(self):
        with self.assertRaises(RuntimeError):
            with self.coordinator.workflow_execution():
                raise RuntimeError("workflow failed")

        with self.coordinator.acquire_maintenance(timeout=0):
            pass

    def test_invalid_timeout_is_rejected(self):
        for timeout in (-1, float("inf"), float("nan"), True, "1"):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ValueError):
                    with self.coordinator.workflow_execution(timeout=timeout):
                        pass


if __name__ == "__main__":
    unittest.main()
