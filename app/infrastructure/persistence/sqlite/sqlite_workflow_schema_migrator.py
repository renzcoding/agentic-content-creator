"""Execute workflow SQLite schema migrations atomically."""

import sqlite3

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_inspector import (
    SQLiteWorkflowSchemaInspector,
)
from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_migration import (
    SQLiteWorkflowSchemaMigration,
    SQLiteWorkflowSchemaMigrationRegistry,
)


INITIAL_MIGRATION = SQLiteWorkflowSchemaMigration(
    migration_id="workflow-schema-v1",
    source_version=0,
    target_version=1,
    statements=(
        """
        CREATE TABLE workflow_executions (
            workflow_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            metadata_json TEXT NOT NULL
        )
        """,
        """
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
        )
        """,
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
                REFERENCES execution_attempts(execution_id),
            UNIQUE (execution_id, stage_order),
            UNIQUE (execution_id, stage_name)
        )
        """,
    ),
)


CHECKPOINT_MIGRATION = SQLiteWorkflowSchemaMigration(
    migration_id="workflow-schema-v2-checkpoints",
    source_version=1,
    target_version=2,
    statements=(
        """
        CREATE TABLE workflow_checkpoints (
            checkpoint_id TEXT PRIMARY KEY,
            execution_id TEXT NOT NULL,
            stage_order INTEGER NOT NULL,
            stage_name TEXT NOT NULL,
            checkpoint_sequence INTEGER NOT NULL
                CHECK (checkpoint_sequence > 0),
            schema_version INTEGER NOT NULL
                CHECK (schema_version > 0),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (execution_id, stage_order)
                REFERENCES stage_execution_records(
                    execution_id, stage_order
                ),
            UNIQUE (execution_id, checkpoint_sequence)
        )
        """,
    ),
)


DEFAULT_MIGRATIONS = (INITIAL_MIGRATION, CHECKPOINT_MIGRATION)


class SQLiteWorkflowSchemaMigrator:
    """Initialize, adopt, and migrate workflow database schemas."""

    def __init__(
        self,
        registry: SQLiteWorkflowSchemaMigrationRegistry | None = None,
    ) -> None:
        self.registry = registry or SQLiteWorkflowSchemaMigrationRegistry(
            DEFAULT_MIGRATIONS
        )

    def initialize(self, connection: sqlite3.Connection) -> int:
        """Initialize or migrate a database inside one write transaction."""
        if connection.in_transaction:
            raise RuntimeError(
                "Schema migration requires a connection outside a transaction."
            )

        connection.execute("PRAGMA foreign_keys = ON")

        if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("SQLite foreign-key enforcement could not be enabled.")

        connection.execute("BEGIN IMMEDIATE")

        try:
            version = SQLiteWorkflowSchemaInspector.inspect(connection)
            objects = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE name NOT LIKE 'sqlite_%'
                """
            ).fetchall()

            if version == 0 and objects:
                # Recognized legacy schema: preserve all existing records.
                initial_migration = self.registry.get_migration(0)
                connection.execute(
                    f"PRAGMA user_version = {initial_migration.target_version}"
                )
                version = initial_migration.target_version

            while version < self.registry.current_version:
                migration = self.registry.get_migration(version)

                for statement in migration.statements:
                    connection.execute(statement)

                # The target version and its structure are verified together.
                # Both changes remain protected by the same transaction.
                connection.execute(
                    f"PRAGMA user_version = {migration.target_version}"
                )
                version = migration.target_version

                verified_version = SQLiteWorkflowSchemaInspector.inspect(
                    connection
                )
                if verified_version != version:
                    raise RuntimeError(
                        "Workflow schema migration verification failed."
                    )

            if version != self.registry.current_version:
                raise ValueError(
                    f"Unsupported workflow schema version: {version}."
                )

            verified_version = SQLiteWorkflowSchemaInspector.inspect(connection)
            if verified_version != self.registry.current_version:
                raise RuntimeError(
                    "Workflow database schema verification failed."
                )

            connection.commit()
            return verified_version

        except Exception:
            connection.rollback()
            raise
