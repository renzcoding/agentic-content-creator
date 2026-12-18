"""Test immutable workflow SQLite schema migration contracts."""

import unittest
from dataclasses import FrozenInstanceError

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_migration import (
    SQLiteWorkflowSchemaMigration,
    SQLiteWorkflowSchemaMigrationRegistry,
)


class TestSQLiteWorkflowSchemaMigration(unittest.TestCase):
    def create_migration(self, **overrides):
        values = {
            "migration_id": "workflow-schema-v1",
            "source_version": 0,
            "target_version": 1,
            "statements": ("CREATE TABLE example (id INTEGER PRIMARY KEY)",),
        }
        values.update(overrides)
        return SQLiteWorkflowSchemaMigration(**values)

    def test_rejects_empty_migration_registry(self):
        with self.assertRaisesRegex(ValueError, "initial migration"):
            SQLiteWorkflowSchemaMigrationRegistry(())

    def test_migration_contract_is_immutable(self):
        migration = self.create_migration()

        with self.assertRaises(FrozenInstanceError):
            migration.target_version = 2

    def test_rejects_invalid_version_transition(self):
        with self.assertRaisesRegex(ValueError, "target version"):
            self.create_migration(target_version=2)

    def test_rejects_boolean_version(self):
        with self.assertRaisesRegex(ValueError, "source version"):
            self.create_migration(source_version=True)

    def test_rejects_empty_statements(self):
        with self.assertRaisesRegex(ValueError, "non-empty tuple"):
            self.create_migration(statements=())

    def test_rejects_mutable_statement_collection(self):
        with self.assertRaisesRegex(ValueError, "immutable tuple"):
            SQLiteWorkflowSchemaMigrationRegistry([])

    def test_registry_exposes_sequential_migrations(self):
        first = self.create_migration()
        second = self.create_migration(
            migration_id="workflow-schema-v2",
            source_version=1,
            target_version=2,
        )
        registry = SQLiteWorkflowSchemaMigrationRegistry((first, second))

        self.assertEqual(registry.current_version, 2)
        self.assertEqual(registry.migrations, (first, second))
        self.assertIs(registry.get_migration(1), second)

    def test_registry_rejects_duplicate_migration_ids(self):
        first = self.create_migration()
        second = self.create_migration(
            source_version=1,
            target_version=2,
        )

        with self.assertRaisesRegex(ValueError, "Duplicate"):
            SQLiteWorkflowSchemaMigrationRegistry((first, second))

    def test_registry_rejects_missing_version_path(self):
        migration = self.create_migration(
            source_version=1,
            target_version=2,
        )

        with self.assertRaisesRegex(ValueError, "sequential"):
            SQLiteWorkflowSchemaMigrationRegistry((migration,))

    def test_registry_rejects_out_of_order_migrations(self):
        first = self.create_migration(
            migration_id="workflow-schema-v2",
            source_version=1,
            target_version=2,
        )
        second = self.create_migration()

        with self.assertRaisesRegex(ValueError, "sequential"):
            SQLiteWorkflowSchemaMigrationRegistry((first, second))

    def test_rejects_unknown_migration_version(self):
        registry = SQLiteWorkflowSchemaMigrationRegistry(
            (self.create_migration(),)
        )

        with self.assertRaisesRegex(ValueError, "No workflow schema migration"):
            registry.get_migration(1)


if __name__ == "__main__":
    unittest.main()
