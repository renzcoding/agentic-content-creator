"""Test workflow database backup operation result models."""

import unittest
from dataclasses import FrozenInstanceError

from app.application.workflow_database_backup_result import (
    WorkflowDatabaseBackupResult,
)
from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)


class TestWorkflowDatabaseBackupResult(unittest.TestCase):
    """Test backup operation result validation and behavior."""

    def test_create_completed_backup_result(self):
        result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.COMPLETED,
            operation="backup",
            artifact_path="outputs/backups/workflow/test",
            checksum="a" * 64,
        )

        self.assertEqual(result.operation, "backup")
        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.COMPLETED)
        self.assertEqual(result.checksum, "a" * 64)

    def test_normalizes_operation_and_checksum(self):
        result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.COMPLETED,
            operation=" BACKUP ",
            checksum="A" * 64,
        )

        self.assertEqual(result.operation, "backup")
        self.assertEqual(result.checksum, "a" * 64)

    def test_normalizes_optional_text_fields(self):
        result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation="restore",
            artifact_path="  backup.db  ",
            error="  Restore failed.  ",
        )

        self.assertEqual(result.artifact_path, "backup.db")
        self.assertEqual(result.error, "Restore failed.")

    def test_reject_whitespace_only_artifact_path(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                artifact_path="   ",
            )

    def test_reject_non_string_artifact_path(self):
        with self.assertRaises(TypeError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                artifact_path=123,
            )

    def test_create_failed_result(self):
        result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation="restore",
            error="Restore validation failed.",
        )

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.error, "Restore validation failed.")

    def test_reject_invalid_status(self):
        with self.assertRaises(TypeError):
            WorkflowDatabaseBackupResult(
                status="completed",
                operation="backup",
            )

    def test_reject_invalid_operation(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="delete",
            )

    def test_reject_empty_operation(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation=" ",
            )

    def test_reject_non_string_operation(self):
        with self.assertRaises(TypeError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation=123,
            )

    def test_completed_result_rejects_error(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                error="Unexpected error.",
            )

    def test_failed_result_requires_error(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.FAILED,
                operation="backup",
            )

    def test_reject_invalid_checksum_length(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                checksum="abc",
            )

    def test_reject_non_hexadecimal_checksum(self):
        with self.assertRaises(ValueError):
            WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                checksum="z" * 64,
            )

    def test_result_is_immutable(self):
        result = WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.COMPLETED,
            operation="validate",
        )

        with self.assertRaises(FrozenInstanceError):
            result.operation = "restore"


if __name__ == "__main__":
    unittest.main()
