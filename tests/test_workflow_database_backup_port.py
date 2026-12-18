"""Test the workflow database backup infrastructure contract."""

import unittest
from abc import ABC

from app.application.ports.workflow_database_backup_port import (
    WorkflowDatabaseBackupPort,
)


class TestWorkflowDatabaseBackupPort(unittest.TestCase):
    """Test backup port abstraction and required operations."""

    def test_port_is_abstract(self):
        self.assertTrue(
            issubclass(WorkflowDatabaseBackupPort, ABC)
        )

    def test_port_defines_required_operations(self):
        expected_methods = {
            "backup",
            "validate",
            "restore",
        }

        self.assertTrue(
            expected_methods.issubset(
                set(WorkflowDatabaseBackupPort.__abstractmethods__)
            )
        )

    def test_incomplete_adapter_cannot_be_instantiated(self):
        class IncompleteBackupAdapter(WorkflowDatabaseBackupPort):
            pass

        with self.assertRaises(TypeError):
            IncompleteBackupAdapter()


if __name__ == "__main__":
    unittest.main()
