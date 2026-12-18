"""Test atomic workflow SQLite schema initialization and migration."""

import sqlite3
import unittest

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_inspector import (
    SQLiteWorkflowSchemaInspector,
)
from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_migrator import (
    SQLiteWorkflowSchemaMigrator,
)


class TestSQLiteWorkflowSchemaMigrator(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.migrator = SQLiteWorkflowSchemaMigrator()

    def tearDown(self):
        self.connection.close()

    def test_initializes_empty_database_to_version_one(self):
        version = self.migrator.initialize(self.connection)

        self.assertEqual(version, 1)
        self.assertEqual(
            self.connection.execute("PRAGMA user_version").fetchone()[0],
            1,
        )
        self.assertEqual(
            SQLiteWorkflowSchemaInspector.inspect(self.connection),
            1,
        )

    def test_initialization_is_idempotent(self):
        self.assertEqual(self.migrator.initialize(self.connection), 1)
        self.assertEqual(self.migrator.initialize(self.connection), 1)

    def test_adopts_legacy_schema_without_modifying_records(self):
        self.connection.executescript(
            """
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

            INSERT INTO workflow_executions VALUES (
                'legacy-1', 'completed', '2026-01-01',
                '2026-01-01', '{}'
            );
            """
        )

        version = self.migrator.initialize(self.connection)

        row = self.connection.execute(
            "SELECT workflow_id, status FROM workflow_executions"
        ).fetchone()

        self.assertEqual(version, 1)
        self.assertEqual(row, ("legacy-1", "completed"))

    def test_rejects_incompatible_schema_without_modification(self):
        self.connection.execute(
            "CREATE TABLE unrelated (id INTEGER PRIMARY KEY)"
        )

        with self.assertRaises(ValueError):
            self.migrator.initialize(self.connection)

        self.assertEqual(
            self.connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall(),
            [("unrelated",)],
        )
        self.assertEqual(
            self.connection.execute("PRAGMA user_version").fetchone()[0],
            0,
        )

    def test_rejects_connection_already_in_transaction(self):
        self.connection.execute("BEGIN")

        with self.assertRaisesRegex(RuntimeError, "outside a transaction"):
            self.migrator.initialize(self.connection)

    def test_rolls_back_failed_migration(self):
        self.connection.execute(
            "CREATE TABLE workflow_executions (id INTEGER PRIMARY KEY)"
        )
        self.connection.commit()

        with self.assertRaises(ValueError):
            self.migrator.initialize(self.connection)

        tables = self.connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        self.assertEqual(tables, [("workflow_executions",)])
        self.assertEqual(
            self.connection.execute("PRAGMA user_version").fetchone()[0],
            0,
        )

    def test_enables_foreign_key_enforcement(self):
        self.migrator.initialize(self.connection)

        self.assertEqual(
            self.connection.execute("PRAGMA foreign_keys").fetchone()[0],
            1,
        )


if __name__ == "__main__":
    unittest.main()
