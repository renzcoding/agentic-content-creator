"""Inspect and classify supported workflow SQLite database schemas."""

import re
import sqlite3


class SQLiteWorkflowSchemaInspector:
    """Recognize empty, legacy, and supported workflow database schemas."""

    CURRENT_VERSION = 2

    REQUIRED_TABLES = frozenset({
        "workflow_executions",
        "execution_attempts",
        "stage_execution_records",
    })

    CHECKPOINT_TABLES = REQUIRED_TABLES | {"workflow_checkpoints"}

    TABLE_COLUMNS = {
        "workflow_executions": (
            ("workflow_id", "TEXT", 0, 1),
            ("status", "TEXT", 1, 0),
            ("created_at", "TEXT", 1, 0),
            ("updated_at", "TEXT", 1, 0),
            ("metadata_json", "TEXT", 1, 0),
        ),
        "execution_attempts": (
            ("execution_id", "TEXT", 0, 1),
            ("workflow_id", "TEXT", 1, 0),
            ("attempt_number", "INTEGER", 1, 0),
            ("status", "TEXT", 1, 0),
            ("started_at", "TEXT", 1, 0),
            ("finished_at", "TEXT", 0, 0),
            ("error", "TEXT", 0, 0),
        ),
        "stage_execution_records": (
            ("id", "INTEGER", 0, 1),
            ("execution_id", "TEXT", 1, 0),
            ("stage_name", "TEXT", 1, 0),
            ("stage_order", "INTEGER", 1, 0),
            ("status", "TEXT", 1, 0),
            ("started_at", "TEXT", 1, 0),
            ("finished_at", "TEXT", 0, 0),
            ("error", "TEXT", 0, 0),
        ),
    }

    FOREIGN_KEYS = {
        "execution_attempts": {
            (
                "workflow_id",
                "workflow_executions",
                "workflow_id",
                "NO ACTION",
                "NO ACTION",
                "NONE",
            ),
        },
        "stage_execution_records": {
            (
                "execution_id",
                "execution_attempts",
                "execution_id",
                "NO ACTION",
                "NO ACTION",
                "NONE",
            ),
        },
        "workflow_executions": set(),
    }

    UNIQUE_CONSTRAINTS = {
        "workflow_executions": set(),
        "execution_attempts": {
            frozenset({"workflow_id", "attempt_number"}),
        },
        "stage_execution_records": {
            frozenset({"execution_id", "stage_order"}),
            frozenset({"execution_id", "stage_name"}),
        },
    }

    PRIMARY_KEYS = {
        "workflow_executions": ("workflow_id",),
        "execution_attempts": ("execution_id",),
        "stage_execution_records": ("id",),
    }

    V2_TABLE_COLUMNS = {
        **TABLE_COLUMNS,
        "workflow_checkpoints": (
            ("checkpoint_id", "TEXT", 0, 1),
            ("execution_id", "TEXT", 1, 0),
            ("stage_order", "INTEGER", 1, 0),
            ("stage_name", "TEXT", 1, 0),
            ("checkpoint_sequence", "INTEGER", 1, 0),
            ("schema_version", "INTEGER", 1, 0),
            ("payload_json", "TEXT", 1, 0),
            ("created_at", "TEXT", 1, 0),
        ),
    }

    V2_FOREIGN_KEYS = {
        **FOREIGN_KEYS,
        "workflow_checkpoints": {
            (
                "execution_id",
                "stage_execution_records",
                "execution_id",
                "NO ACTION",
                "NO ACTION",
                "NONE",
            ),
            (
                "stage_order",
                "stage_execution_records",
                "stage_order",
                "NO ACTION",
                "NO ACTION",
                "NONE",
            ),
        },
    }

    V2_UNIQUE_CONSTRAINTS = {
        **UNIQUE_CONSTRAINTS,
        "workflow_checkpoints": {
            frozenset({"execution_id", "checkpoint_sequence"}),
        },
    }

    V2_PRIMARY_KEYS = {
        **PRIMARY_KEYS,
        "workflow_checkpoints": ("checkpoint_id",),
    }

    @classmethod
    def inspect(cls, connection: sqlite3.Connection) -> int:
        """Return the recognized schema version or reject the database."""
        version_row = connection.execute(
            "PRAGMA user_version"
        ).fetchone()

        if version_row is None:
            raise ValueError("Workflow database schema version is unavailable.")

        version = version_row[0]
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("Workflow database schema version is invalid.")

        if version < 0 or version > cls.CURRENT_VERSION:
            raise ValueError(
                f"Unsupported workflow database schema version: {version}."
            )

        objects = connection.execute(
            """
            SELECT type, name
            FROM sqlite_master
            WHERE name NOT LIKE 'sqlite_%'
            """
        ).fetchall()

        tables = {
            name for object_type, name in objects
            if object_type == "table"
        }

        if version == 0 and not objects:
            return 0

        expected_tables = (
            cls.CHECKPOINT_TABLES if version == 2 else cls.REQUIRED_TABLES
        )
        if tables != expected_tables:
            raise ValueError(
                "Workflow database contains an unknown or incomplete schema."
            )

        unsupported_objects = [
            (object_type, name)
            for object_type, name in objects
            if object_type != "table"
        ]
        if unsupported_objects:
            raise ValueError(
                "Workflow database contains unsupported schema objects."
            )

        schema_version = 2 if version == 2 else 1
        cls._verify_tables(connection, schema_version)
        if schema_version == 2:
            cls._verify_checkpoint_constraints(connection)

        if version == 0:
            return 0

        return version

    @classmethod
    def _verify_tables(
        cls,
        connection: sqlite3.Connection,
        schema_version: int = 1,
    ) -> None:
        """Verify columns, primary keys, foreign keys, and unique constraints."""
        if schema_version == 2:
            table_columns = cls.V2_TABLE_COLUMNS
            foreign_keys_by_table = cls.V2_FOREIGN_KEYS
            unique_constraints_by_table = cls.V2_UNIQUE_CONSTRAINTS
            primary_keys_by_table = cls.V2_PRIMARY_KEYS
        else:
            table_columns = cls.TABLE_COLUMNS
            foreign_keys_by_table = cls.FOREIGN_KEYS
            unique_constraints_by_table = cls.UNIQUE_CONSTRAINTS
            primary_keys_by_table = cls.PRIMARY_KEYS

        for table_name, expected_columns in table_columns.items():
            rows = connection.execute(
                f'PRAGMA table_info("{table_name}")'
            ).fetchall()

            actual_columns = tuple(
                (row[1], row[2].upper(), row[3], row[5])
                for row in rows
            )

            if actual_columns != expected_columns:
                raise ValueError(
                    f"Workflow database table '{table_name}' has "
                    "an incompatible column definition."
                )

            primary_key = tuple(
                row[1] for row in rows if row[5] > 0
            )
            if primary_key != primary_keys_by_table[table_name]:
                raise ValueError(
                    f"Workflow database table '{table_name}' "
                    "has an incompatible primary key."
                )

            foreign_keys = {
                (
                    row[3],
                    row[2],
                    row[4],
                    row[5].upper(),
                    row[6].upper(),
                    row[7].upper(),
                )
                for row in connection.execute(
                    f'PRAGMA foreign_key_list("{table_name}")'
                ).fetchall()
            }
            if foreign_keys != foreign_keys_by_table[table_name]:
                raise ValueError(
                    f"Workflow database table '{table_name}' "
                    "has incompatible foreign keys."
                )

            unique_constraints = set()
            for index in connection.execute(
                f'PRAGMA index_list("{table_name}")'
            ).fetchall():
                if index[2] and index[3] == "u":
                    columns = frozenset(
                        row[2]
                        for row in connection.execute(
                            f'PRAGMA index_info("{index[1]}")'
                        ).fetchall()
                    )
                    unique_constraints.add(columns)

            if unique_constraints != unique_constraints_by_table[table_name]:
                raise ValueError(
                    f"Workflow database table '{table_name}' "
                    "has incompatible unique constraints."
                )

    @classmethod
    def _verify_checkpoint_constraints(
        cls,
        connection: sqlite3.Connection,
    ) -> None:
        """Verify required positive-value constraints on checkpoints."""
        row = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name = 'workflow_checkpoints'
            """
        ).fetchone()

        if row is None or not isinstance(row[0], str):
            raise ValueError(
                "Workflow checkpoint table definition is unavailable."
            )

        required_constraints = (
            r"CHECK\s*\(\s*checkpoint_sequence\s*>\s*0\s*\)",
            r"CHECK\s*\(\s*schema_version\s*>\s*0\s*\)",
        )

        for constraint in required_constraints:
            if re.search(constraint, row[0], re.IGNORECASE) is None:
                raise ValueError(
                    "Workflow checkpoint table has missing or "
                    "incompatible CHECK constraints."
                )
