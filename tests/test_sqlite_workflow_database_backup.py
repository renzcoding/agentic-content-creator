"""Test SQLite workflow database backup and validation."""

import json
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path

from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)
from app.application.workflow_maintenance_coordinator import (
    WorkflowMaintenanceCoordinator,
)
from app.infrastructure.persistence.sqlite.sqlite_workflow_database_backup import (
    SQLiteWorkflowDatabaseBackup,
)


class TestSQLiteWorkflowDatabaseBackup(unittest.TestCase):
    """Test backup publication, validation, and failure handling."""

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.database_path = self.root / "source.db"
        self.backup_root = self.root / "backups"

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.executescript(
                    """
                    PRAGMA foreign_keys = ON;

                CREATE TABLE workflow_executions (
                    workflow_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                );

                CREATE TABLE execution_attempts (
                    execution_id TEXT PRIMARY KEY,
                    workflow_id TEXT NOT NULL,
                    attempt_number INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    error TEXT,
                    FOREIGN KEY (workflow_id)
                        REFERENCES workflow_executions(workflow_id),
                    UNIQUE (workflow_id, attempt_number)
                );

                CREATE TABLE stage_execution_records (
                    id INTEGER PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    stage_name TEXT NOT NULL,
                    stage_order INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    error TEXT,
                    FOREIGN KEY (execution_id)
                        REFERENCES execution_attempts(execution_id),
                    UNIQUE (execution_id, stage_order),
                    UNIQUE (execution_id, stage_name)
                );

                CREATE TABLE workflow_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    stage_order INTEGER NOT NULL,
                    stage_name TEXT NOT NULL,
                    checkpoint_sequence INTEGER NOT NULL
                        CHECK(checkpoint_sequence > 0),
                    schema_version INTEGER NOT NULL
                        CHECK(schema_version > 0),
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (execution_id, stage_order)
                        REFERENCES stage_execution_records(
                            execution_id, stage_order
                        ),
                    UNIQUE (execution_id, checkpoint_sequence)
                );

                PRAGMA user_version = 2;

                INSERT INTO workflow_executions VALUES (
                    'workflow-1', 'completed', '2026-01-01',
                    '2026-01-01', '{}'
                    );

                INSERT INTO execution_attempts VALUES (
                    'execution-1', 'workflow-1', 1, 'completed',
                    '2026-01-01T00:00:00+00:00',
                    '2026-01-01T00:01:00+00:00', NULL
                );

                INSERT INTO stage_execution_records (
                    execution_id, stage_name, stage_order, status,
                    started_at, finished_at, error
                ) VALUES (
                    'execution-1', 'content_generation', 1, 'completed',
                    '2026-01-01T00:00:00+00:00',
                    '2026-01-01T00:01:00+00:00', NULL
                );

                INSERT INTO workflow_checkpoints VALUES (
                    'checkpoint-1', 'execution-1', 1,
                    'content_generation', 1, 1,
                    '{"content":{"title":"Checkpoint test"}}',
                    '2026-01-01T00:01:00+00:00'
                );
                    """
                )

        self.adapter = SQLiteWorkflowDatabaseBackup(
            database_path=str(self.database_path),
            backup_root=str(self.backup_root),
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_backup_creates_database_and_manifest(self):
        result = self.adapter.backup()

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.COMPLETED,
        )
        self.assertTrue(
            (Path(result.artifact_path) / "workflow_executions.db").is_file()
        )
        self.assertTrue(
            (Path(result.artifact_path) / "manifest.json").is_file()
        )
        self.assertEqual(len(result.checksum), 64)

    def test_backup_artifact_can_be_validated(self):
        backup_result = self.adapter.backup()

        validation_result = self.adapter.validate(
            backup_result.artifact_path
        )

        self.assertEqual(
            validation_result.status,
            WorkflowDatabaseBackupStatus.COMPLETED,
        )
        self.assertEqual(
            validation_result.checksum,
            backup_result.checksum,
        )

    def test_backup_preserves_source_records(self):
        result = self.adapter.backup()
        backup_database = (
            Path(result.artifact_path) / "workflow_executions.db"
        )

        with closing(sqlite3.connect(backup_database)) as connection:
            row = connection.execute(
                "SELECT workflow_id FROM workflow_executions"
            ).fetchone()

        self.assertEqual(row[0], "workflow-1")

    def test_backup_preserves_checkpoint_payload(self):
        result = self.adapter.backup()
        backup_database = (
            Path(result.artifact_path) / self.adapter.DATABASE_FILENAME
        )

        with closing(sqlite3.connect(backup_database)) as connection:
            row = connection.execute(
                """
                SELECT execution_id, stage_order, stage_name,
                       checkpoint_sequence, schema_version, payload_json
                FROM workflow_checkpoints
                WHERE checkpoint_id = 'checkpoint-1'
                """
            ).fetchone()

        self.assertEqual(
            row,
            (
                "execution-1",
                1,
                "content_generation",
                1,
                1,
                '{"content":{"title":"Checkpoint test"}}',
            ),
        )

    def test_restore_recovers_checkpoint_payload(self):
        backup = self.adapter.backup()

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "DELETE FROM workflow_checkpoints "
                    "WHERE checkpoint_id = 'checkpoint-1'"
                )

        coordinator = WorkflowMaintenanceCoordinator()
        with coordinator.acquire_maintenance() as lease:
            result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.COMPLETED,
        )

        with closing(sqlite3.connect(self.database_path)) as connection:
            row = connection.execute(
                """
                SELECT execution_id, stage_name, payload_json
                FROM workflow_checkpoints
                WHERE checkpoint_id = 'checkpoint-1'
                """
            ).fetchone()

        self.assertEqual(
            row,
            (
                "execution-1",
                "content_generation",
                '{"content":{"title":"Checkpoint test"}}',
            ),
        )

    def test_manifest_contains_required_metadata(self):
        result = self.adapter.backup()
        manifest_path = Path(result.artifact_path) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["format_version"], 1)
        self.assertEqual(manifest["validation"]["integrity_check"], "ok")
        self.assertEqual(manifest["validation"]["foreign_key_violations"], 0)
        self.assertEqual(manifest["sha256"], result.checksum)

    def test_validation_rejects_modified_database(self):
        result = self.adapter.backup()
        database_path = (
            Path(result.artifact_path) / "workflow_executions.db"
        )

        with database_path.open("ab") as database_file:
            database_file.write(b"tampered")

        validation = self.adapter.validate(result.artifact_path)

        self.assertEqual(
            validation.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_validation_rejects_missing_manifest(self):
        result = self.adapter.backup()
        manifest_path = Path(result.artifact_path) / "manifest.json"
        manifest_path.unlink()

        validation = self.adapter.validate(result.artifact_path)

        self.assertEqual(
            validation.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_validation_rejects_unsupported_manifest_version(self):
        result = self.adapter.backup()
        manifest_path = Path(result.artifact_path) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["format_version"] = 999
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        validation = self.adapter.validate(result.artifact_path)

        self.assertEqual(
            validation.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_backup_rejects_missing_source_database(self):
        adapter = SQLiteWorkflowDatabaseBackup(
            database_path=str(self.root / "missing.db"),
            backup_root=str(self.backup_root),
        )

        result = adapter.backup()

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_backup_rejects_database_without_required_tables(self):
        invalid_database = self.root / "invalid.db"
        with closing(sqlite3.connect(invalid_database)) as connection:
            with connection:
                connection.execute("CREATE TABLE unrelated (id INTEGER)")

        adapter = SQLiteWorkflowDatabaseBackup(
            database_path=str(invalid_database),
            backup_root=str(self.backup_root),
        )

        result = adapter.backup()

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_validation_rejects_invalid_manifest_metadata(self):
        invalid_values = (
            ("file_size", True),
            ("schema_version", True),
            ("sha256", "not-a-checksum"),
            ("created_at", "not-a-timestamp"),
            ("source_database", ""),
            ("sqlite_version", None),
        )

        for field, value in invalid_values:
            with self.subTest(field=field, value=value):
                result = self.adapter.backup()
                manifest_path = Path(result.artifact_path) / "manifest.json"
                manifest = json.loads(
                    manifest_path.read_text(encoding="utf-8")
                )
                manifest[field] = value
                manifest_path.write_text(
                    json.dumps(manifest),
                    encoding="utf-8",
                )

                validation = self.adapter.validate(result.artifact_path)

                self.assertEqual(
                    validation.status,
                    WorkflowDatabaseBackupStatus.FAILED,
                )

    def test_validation_rejects_boolean_foreign_key_count(self):
        result = self.adapter.backup()
        manifest_path = Path(result.artifact_path) / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["validation"]["foreign_key_violations"] = False
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        validation = self.adapter.validate(result.artifact_path)

        self.assertEqual(
            validation.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_validation_rejects_corrupt_database_with_updated_checksum(self):
        result = self.adapter.backup()
        artifact = Path(result.artifact_path)
        database_path = artifact / "workflow_executions.db"
        manifest_path = artifact / "manifest.json"

        with database_path.open("r+b") as database_file:
            database_file.seek(100)
            database_file.write(b"CORRUPTED")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["sha256"] = self.adapter._calculate_checksum(database_path)
        manifest["file_size"] = database_path.stat().st_size
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        validation = self.adapter.validate(result.artifact_path)

        self.assertEqual(
            validation.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_backup_rejects_symlink_source_database(self):
        symlink_path = self.root / "source-link.db"
        symlink_path.symlink_to(self.database_path)

        adapter = SQLiteWorkflowDatabaseBackup(
            database_path=str(symlink_path),
            backup_root=str(self.backup_root),
        )

        result = adapter.backup()

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )

    def test_restore_requires_maintenance_authorization(self):
        with self.assertRaises(TypeError):
            self.adapter.restore("backup-artifact")

    def test_restore_rejects_released_maintenance_authorization(self):
        lease = WorkflowMaintenanceCoordinator().acquire_maintenance()
        lease.release()

        result = self.adapter.restore("backup-artifact", lease)

        self.assertEqual(
            result.status,
            WorkflowDatabaseBackupStatus.FAILED,
        )
        self.assertIn("released", result.error)

    def test_restore_replaces_active_database_and_retains_protective_backup(self):
        backup = self.adapter.backup()

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE workflow_executions SET status = 'failed' "
                    "WHERE workflow_id = 'workflow-1'"
                )

        coordinator = WorkflowMaintenanceCoordinator()
        with coordinator.acquire_maintenance() as lease:
            result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.COMPLETED)
        self.assertEqual(result.checksum, backup.checksum)

        with closing(sqlite3.connect(self.database_path)) as connection:
            status = connection.execute(
                "SELECT status FROM workflow_executions WHERE workflow_id = 'workflow-1'"
            ).fetchone()[0]

        self.assertEqual(status, "completed")
        protective = list(self.root.glob(".workflow-protective-*.db"))
        self.assertEqual(len(protective), 1)
        self.assertTrue(protective[0].is_file())

    def test_restore_cleans_partial_protective_backup_when_snapshot_creation_fails(self):
        backup = self.adapter.backup()
        coordinator = WorkflowMaintenanceCoordinator()

        with patch.object(
            self.adapter,
            "_copy_database",
            side_effect=OSError("simulated protective snapshot failure"),
        ):
            with coordinator.acquire_maintenance() as lease:
                result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("Active database unchanged", result.error)
        self.assertFalse(list(self.root.glob(".workflow-protective-*.db")))
        self.assertTrue(self.database_path.is_file())

    def test_restore_rejects_invalid_artifact_without_changing_active_database(self):
        backup = self.adapter.backup()
        database = Path(backup.artifact_path) / self.adapter.DATABASE_FILENAME

        with database.open("ab") as database_file:
            database_file.write(b"invalid")

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE workflow_executions SET status = 'failed' "
                    "WHERE workflow_id = 'workflow-1'"
                )

        coordinator = WorkflowMaintenanceCoordinator()
        with coordinator.acquire_maintenance() as lease:
            result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("Active database unchanged", result.error)

        with closing(sqlite3.connect(self.database_path)) as connection:
            status = connection.execute(
                "SELECT status FROM workflow_executions WHERE workflow_id = 'workflow-1'"
            ).fetchone()[0]

        self.assertEqual(status, "failed")
        self.assertFalse(list(self.root.glob(".workflow-protective-*.db")))

    def test_restore_rejects_existing_sqlite_sidecar_without_replacement(self):
        backup = self.adapter.backup()
        sidecar = Path(f"{self.database_path}-wal")
        sidecar.write_bytes(b"preserve")

        coordinator = WorkflowMaintenanceCoordinator()
        with coordinator.acquire_maintenance() as lease:
            result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("Active database unchanged", result.error)
        self.assertIn("sidecar", result.error)
        self.assertEqual(sidecar.read_bytes(), b"preserve")

    def test_restore_rolls_back_when_post_replacement_verification_fails(self):
        backup = self.adapter.backup()

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE workflow_executions SET status = 'failed' "
                    "WHERE workflow_id = 'workflow-1'"
                )

        original_inspect = self.adapter._inspect_database
        calls = {"count": 0}

        def fail_post_restore_once(database_path):
            calls["count"] += 1
            if calls["count"] == 4:
                raise ValueError("simulated post-replacement verification failure")
            return original_inspect(database_path)

        coordinator = WorkflowMaintenanceCoordinator()
        with patch.object(
            self.adapter,
            "_inspect_database",
            side_effect=fail_post_restore_once,
        ):
            with coordinator.acquire_maintenance() as lease:
                result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("successfully rolled back", result.error)

        with closing(sqlite3.connect(self.database_path)) as connection:
            status = connection.execute(
                "SELECT status FROM workflow_executions WHERE workflow_id = 'workflow-1'"
            ).fetchone()[0]

        self.assertEqual(status, "failed")
        self.assertEqual(len(list(self.root.glob(".workflow-protective-*.db"))), 1)

    def test_restore_reports_rollback_failure_and_retains_protective_backup(self):
        backup = self.adapter.backup()

        with closing(sqlite3.connect(self.database_path)) as connection:
            with connection:
                connection.execute(
                    "UPDATE workflow_executions SET status = 'failed' "
                    "WHERE workflow_id = 'workflow-1'"
                )

        original_inspect = self.adapter._inspect_database
        original_copy = self.adapter._copy_database
        inspect_calls = {"count": 0}
        copy_calls = {"count": 0}

        def fail_post_restore_once(database_path):
            inspect_calls["count"] += 1
            if inspect_calls["count"] == 4:
                raise ValueError("simulated verification failure")
            return original_inspect(database_path)

        def fail_rollback_copy(source_path, destination_path):
            copy_calls["count"] += 1
            if copy_calls["count"] == 3:
                raise OSError("simulated rollback copy failure")
            return original_copy(source_path, destination_path)

        coordinator = WorkflowMaintenanceCoordinator()
        with (
            patch.object(
                self.adapter,
                "_inspect_database",
                side_effect=fail_post_restore_once,
            ),
            patch.object(
                self.adapter,
                "_copy_database",
                side_effect=fail_rollback_copy,
            ),
        ):
            with coordinator.acquire_maintenance() as lease:
                result = self.adapter.restore(backup.artifact_path, lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertIn("CRITICAL: rollback failed", result.error)
        self.assertIn("Protective backup retained", result.error)
        self.assertEqual(len(list(self.root.glob(".workflow-protective-*.db"))), 1)

    def test_restore_rejects_invalid_artifact_with_active_authorization(self):
        coordinator = WorkflowMaintenanceCoordinator()

        with coordinator.acquire_maintenance() as lease:
            result = self.adapter.restore("missing-artifact", lease)

        self.assertEqual(result.status, WorkflowDatabaseBackupStatus.FAILED)
        self.assertEqual(result.operation, "restore")
        self.assertIn("Backup validation failed", result.error)


if __name__ == "__main__":
    unittest.main()
