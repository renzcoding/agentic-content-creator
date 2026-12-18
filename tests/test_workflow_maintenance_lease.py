"""Test exclusive workflow maintenance lease behavior."""

import unittest

from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)


class TestWorkflowMaintenanceLease(unittest.TestCase):
    def setUp(self):
        self.coordinator = WorkflowMaintenanceCoordinator()

    def test_lease_can_be_used_as_context_manager(self):
        with self.coordinator.acquire_maintenance() as lease:
            self.assertFalse(lease.released)

        self.assertTrue(lease.released)

    def test_assert_active_accepts_current_lease(self):
        with self.coordinator.acquire_maintenance() as lease:
            lease.assert_active()

    def test_assert_active_rejects_released_lease(self):
        lease = self.coordinator.acquire_maintenance()
        lease.release()

        with self.assertRaisesRegex(RuntimeError, "released"):
            lease.assert_active()

    def test_assert_active_rejects_lease_without_current_ownership(self):
        lease = self.coordinator.acquire_maintenance()
        self.coordinator._maintenance_token = object()

        with self.assertRaisesRegex(RuntimeError, "not active"):
            lease.assert_active()

        self.coordinator._maintenance_token = lease._token
        lease.release()

    def test_release_is_idempotent(self):
        lease = self.coordinator.acquire_maintenance()

        lease.release()
        lease.release()

        self.assertTrue(lease.released)

    def test_released_lease_cannot_be_reentered(self):
        lease = self.coordinator.acquire_maintenance()
        lease.release()

        with self.assertRaises(RuntimeError):
            lease.__enter__()

    def test_exception_releases_maintenance_lease(self):
        lease = None

        with self.assertRaises(RuntimeError):
            with self.coordinator.acquire_maintenance() as acquired:
                lease = acquired
                raise RuntimeError("maintenance operation failed")

        self.assertTrue(lease.released)

        with self.coordinator.workflow_execution(timeout=0):
            pass

    def test_timeout_validation(self):
        for timeout in (-1, float("inf"), float("nan"), True, "1"):
            with self.subTest(timeout=timeout):
                with self.assertRaises(ValueError):
                    self.coordinator.acquire_maintenance(timeout=timeout)


if __name__ == "__main__":
    unittest.main()
