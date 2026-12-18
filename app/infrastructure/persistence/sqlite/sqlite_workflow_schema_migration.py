"""Immutable contracts and registry for workflow SQLite schema migrations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SQLiteWorkflowSchemaMigration:
    """Describe one immutable, sequential schema migration."""

    migration_id: str
    source_version: int
    target_version: int
    statements: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.migration_id, str) or not self.migration_id.strip():
            raise ValueError("Migration ID must be a non-empty string.")

        if (
            isinstance(self.source_version, bool)
            or not isinstance(self.source_version, int)
            or self.source_version < 0
        ):
            raise ValueError("Migration source version must be non-negative.")

        if (
            isinstance(self.target_version, bool)
            or not isinstance(self.target_version, int)
            or self.target_version != self.source_version + 1
        ):
            raise ValueError("Migration target version must follow its source.")

        if not isinstance(self.statements, tuple) or not self.statements:
            raise ValueError("Migration statements must be a non-empty tuple.")

        if any(
            not isinstance(statement, str) or not statement.strip()
            for statement in self.statements
        ):
            raise ValueError("Migration statements must be non-empty strings.")


class SQLiteWorkflowSchemaMigrationRegistry:
    """Provide a validated, immutable sequence of schema migrations."""

    def __init__(
        self,
        migrations: tuple[SQLiteWorkflowSchemaMigration, ...],
    ) -> None:
        if not isinstance(migrations, tuple):
            raise ValueError("Migrations must be supplied as an immutable tuple.")

        if not migrations:
            raise ValueError(
                "Migration registry must contain an initial migration."
            )

        expected_version = 0
        migration_ids = set()

        for migration in migrations:
            if not isinstance(migration, SQLiteWorkflowSchemaMigration):
                raise TypeError("Registry entries must be schema migrations.")

            if migration.migration_id in migration_ids:
                raise ValueError("Duplicate migration ID.")

            if migration.source_version != expected_version:
                raise ValueError(
                    "Migrations must form a sequential version path from zero."
                )

            migration_ids.add(migration.migration_id)
            expected_version = migration.target_version

        self._migrations = migrations
        self._current_version = expected_version

    @property
    def migrations(self) -> tuple[SQLiteWorkflowSchemaMigration, ...]:
        return self._migrations

    @property
    def current_version(self) -> int:
        return self._current_version

    def get_migration(
        self,
        source_version: int,
    ) -> SQLiteWorkflowSchemaMigration:
        """Return the migration starting at the requested version."""
        for migration in self._migrations:
            if migration.source_version == source_version:
                return migration

        raise ValueError(
            f"No workflow schema migration starts at version {source_version}."
        )
