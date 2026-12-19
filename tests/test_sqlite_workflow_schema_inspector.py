"""Test workflow SQLite schema inspection and classification."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_inspector import (
    SQLiteWorkflowSchemaInspector,
)
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)


class TestSQLiteWorkflowSchemaInspector(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "workflow.db"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_recognizes_empty_database(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(
                SQLiteWorkflowSchemaInspector.inspect(connection),
                0,
            )

    def test_recognizes_current_schema_version_two(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            self.assertEqual(
                SQLiteWorkflowSchemaInspector.inspect(connection),
                2,
            )

    def test_recognizes_legacy_schema_without_changing_data(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE workflow_checkpoints")
            connection.execute("PRAGMA user_version = 0")
            connection.execute(
                """
                INSERT INTO workflow_executions (
                    workflow_id, status, created_at, updated_at, metadata_json
                )
                VALUES ('legacy-1', 'completed', '2026-01-01',
                        '2026-01-01', '{}')
                """
            )
            connection.commit()

            self.assertEqual(
                SQLiteWorkflowSchemaInspector.inspect(connection),
                0,
            )

            row = connection.execute(
                "SELECT workflow_id FROM workflow_executions"
            ).fetchone()

            self.assertEqual(row[0], "legacy-1")
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone()[0],
                0,
            )

    def test_rejects_incomplete_schema(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute(
                """
                CREATE TABLE workflow_executions (
                    workflow_id TEXT PRIMARY KEY
                )
                """
            )

            with self.assertRaisesRegex(ValueError, "unknown or incomplete"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_unknown_schema_objects(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute(
                "CREATE TABLE unexpected_table (id INTEGER PRIMARY KEY)"
            )

            with self.assertRaisesRegex(ValueError, "unknown or incomplete"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_future_schema_version(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("PRAGMA user_version = 999")

            with self.assertRaisesRegex(ValueError, "Unsupported"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_negative_schema_version(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("PRAGMA user_version = -1")

            with self.assertRaisesRegex(ValueError, "Unsupported"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_incompatible_foreign_key_actions(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE stage_execution_records")
            connection.execute(
                """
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
                        REFERENCES execution_attempts(execution_id)
                        ON DELETE CASCADE,
                    UNIQUE (execution_id, stage_order),
                    UNIQUE (execution_id, stage_name)
                )
                """
            )

            with self.assertRaisesRegex(ValueError, "foreign keys"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_incompatible_unique_constraints(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute(
                "DROP TABLE stage_execution_records"
            )
            connection.execute(
                """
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
                        REFERENCES execution_attempts(execution_id)
                )
                """
            )

            with self.assertRaisesRegex(ValueError, "unique constraints"):
                SQLiteWorkflowSchemaInspector.inspect(connection)


    def test_rejects_missing_checkpoint_sequence_check_constraint(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE workflow_checkpoints")
            connection.execute(
                """
                CREATE TABLE workflow_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    stage_order INTEGER NOT NULL,
                    stage_name TEXT NOT NULL,
                    checkpoint_sequence INTEGER NOT NULL,
                    schema_version INTEGER NOT NULL CHECK (schema_version > 0),
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (execution_id, stage_order)
                        REFERENCES stage_execution_records(
                            execution_id, stage_order
                        ),
                    UNIQUE (execution_id, checkpoint_sequence)
                )
                """
            )

            with self.assertRaisesRegex(ValueError, "CHECK constraints"):
                SQLiteWorkflowSchemaInspector.inspect(connection)

    def test_rejects_incompatible_checkpoint_schema_version_check(self):
        SQLiteWorkflowExecutionRepository(str(self.database_path))

        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("DROP TABLE workflow_checkpoints")
            connection.execute(
                """
                CREATE TABLE workflow_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    stage_order INTEGER NOT NULL,
                    stage_name TEXT NOT NULL,
                    checkpoint_sequence INTEGER NOT NULL
                        CHECK (checkpoint_sequence > 0),
                    schema_version INTEGER NOT NULL CHECK (schema_version >= 0),
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (execution_id, stage_order)
                        REFERENCES stage_execution_records(
                            execution_id, stage_order
                        ),
                    UNIQUE (execution_id, checkpoint_sequence)
                )
                """
            )

            with self.assertRaisesRegex(ValueError, "CHECK constraints"):
                SQLiteWorkflowSchemaInspector.inspect(connection)


if __name__ == "__main__":
    unittest.main()
