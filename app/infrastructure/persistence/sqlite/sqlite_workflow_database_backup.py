"""Provide SQLite backup and validation infrastructure."""

import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_inspector import (
    SQLiteWorkflowSchemaInspector,
)
from app.application.ports.workflow_database_backup_port import (
    WorkflowDatabaseBackupPort,
)
from app.application.workflow_database_backup_result import (
    WorkflowDatabaseBackupResult,
)
from app.application.ports.workflow_maintenance_authorization import (
    WorkflowMaintenanceAuthorization,
)
from app.application.workflow_database_backup_status import (
    WorkflowDatabaseBackupStatus,
)


class SQLiteWorkflowDatabaseBackup(WorkflowDatabaseBackupPort):
    """Create and validate consistent SQLite workflow database backups."""

    FORMAT_VERSION = 1
    DATABASE_FILENAME = "workflow_executions.db"
    MANIFEST_FILENAME = "manifest.json"

    REQUIRED_TABLES = {
        "workflow_executions",
        "execution_attempts",
        "stage_execution_records",
        "workflow_checkpoints",
    }

    def __init__(
        self,
        database_path: str = "outputs/workflow_executions.db",
        backup_root: str = "outputs/backups/workflow",
    ) -> None:
        """Initialize backup paths without modifying the source database."""
        self.database_path = Path(database_path)
        self.backup_root = Path(backup_root)

    def backup(self) -> WorkflowDatabaseBackupResult:
        """Create, validate, and atomically publish a database snapshot."""
        temporary_directory = None

        try:
            if self.database_path.is_symlink() or not self.database_path.is_file():
                raise FileNotFoundError(
                    "Source database must be an existing regular file."
                )

            self.backup_root.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now(timezone.utc)
            artifact_name = timestamp.strftime("%Y%m%dT%H%M%S.%fZ")
            artifact_path = self.backup_root / artifact_name

            if artifact_path.exists():
                raise FileExistsError("Backup destination already exists.")

            temporary_directory = Path(
                tempfile.mkdtemp(
                    prefix=".workflow-backup-",
                    dir=self.backup_root,
                )
            )

            database_copy = temporary_directory / self.DATABASE_FILENAME

            source_uri = f"{self.database_path.resolve().as_uri()}?mode=ro"

            with closing(
                sqlite3.connect(source_uri, uri=True)
            ) as source_connection:
                with closing(
                    sqlite3.connect(database_copy)
                ) as destination_connection:
                    source_connection.backup(destination_connection)
                    destination_connection.commit()

            inspection = self._inspect_database(database_copy)
            checksum = self._calculate_checksum(database_copy)

            manifest = {
                "format_version": self.FORMAT_VERSION,
                "created_at": timestamp.isoformat(),
                "source_database": self.database_path.name,
                "sqlite_version": sqlite3.sqlite_version,
                "schema_version": inspection["schema_version"],
                "validation": {
                    "integrity_check": "ok",
                    "foreign_key_violations": 0,
                },
                "file_size": database_copy.stat().st_size,
                "sha256": checksum,
            }

            manifest_path = temporary_directory / self.MANIFEST_FILENAME
            manifest_path.write_text(
                json.dumps(
                    manifest,
                    indent=2,
                    sort_keys=True,
                ) + "\n",
                encoding="utf-8",
            )

            os.replace(temporary_directory, artifact_path)
            temporary_directory = None

            return WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="backup",
                artifact_path=str(artifact_path),
                checksum=checksum,
            )

        except Exception as error:
            return self._failed_result("backup", error)

        finally:
            if temporary_directory is not None:
                self._remove_temporary_directory(temporary_directory)

    def validate(
        self,
        artifact_path: str,
    ) -> WorkflowDatabaseBackupResult:
        """Validate backup files, manifest, checksum, and SQLite integrity."""
        try:
            if not isinstance(artifact_path, str):
                raise TypeError("Artifact path must be a string.")

            artifact = Path(artifact_path.strip())

            if not artifact.is_dir() or artifact.is_symlink():
                raise ValueError("Backup artifact directory is invalid.")

            database_path = artifact / self.DATABASE_FILENAME
            manifest_path = artifact / self.MANIFEST_FILENAME

            if not database_path.is_file() or database_path.is_symlink():
                raise ValueError("Backup database file is missing or invalid.")

            if not manifest_path.is_file() or manifest_path.is_symlink():
                raise ValueError("Backup manifest file is missing or invalid.")

            manifest = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )

            if not isinstance(manifest, dict):
                raise ValueError("Backup manifest must be a JSON object.")

            self._validate_manifest_metadata(manifest)

            expected_checksum = manifest["sha256"]
            actual_checksum = self._calculate_checksum(database_path)

            if expected_checksum != actual_checksum:
                raise ValueError("Backup checksum verification failed.")

            if manifest.get("file_size") != database_path.stat().st_size:
                raise ValueError("Backup database file size does not match.")

            inspection = self._inspect_database(database_path)

            if manifest.get("schema_version") != inspection["schema_version"]:
                raise ValueError("Backup schema version does not match.")

            return WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="validate",
                artifact_path=str(artifact),
                checksum=actual_checksum,
            )

        except Exception as error:
            return self._failed_result("validate", error)

    def restore(
        self,
        artifact_path: str,
        authorization: WorkflowMaintenanceAuthorization,
    ) -> WorkflowDatabaseBackupResult:
        """Restore a validated snapshot under exclusive maintenance."""
        staging_path = None
        protective_path = None
        protective_checksum = None
        replacement_completed = False

        try:
            if not isinstance(
                authorization,
                WorkflowMaintenanceAuthorization,
            ):
                raise TypeError(
                    "A valid workflow maintenance authorization is required."
                )
            authorization.assert_active()

            validation = self.validate(artifact_path)
            if validation.status is not WorkflowDatabaseBackupStatus.COMPLETED:
                raise ValueError(
                    f"Backup validation failed: {validation.error}"
                )

            artifact_database = (
                Path(artifact_path.strip()) / self.DATABASE_FILENAME
            )
            active_database = self.database_path
            active_parent = active_database.parent
            active_parent.mkdir(parents=True, exist_ok=True)

            if active_database.is_symlink():
                raise ValueError("Active database must not be a symbolic link.")
            if active_database.exists() and not active_database.is_file():
                raise ValueError("Active database must be a regular file.")

            self._assert_no_sqlite_sidecars(active_database)

            if active_database.is_file():
                protective_path = self._create_temporary_database_path(
                    active_parent,
                    ".workflow-protective-",
                )
                self._copy_database(active_database, protective_path)
                self._inspect_database(protective_path)
                protective_checksum = self._calculate_checksum(protective_path)

            staging_path = self._create_temporary_database_path(
                active_parent,
                ".workflow-restore-staging-",
            )
            self._copy_database(artifact_database, staging_path)
            self._inspect_database(staging_path)

            expected_checksum = validation.checksum
            if self._calculate_checksum(staging_path) != expected_checksum:
                raise ValueError("Staged restore database checksum does not match.")

            self._assert_no_sqlite_sidecars(active_database)
            authorization.assert_active()
            os.replace(staging_path, active_database)
            staging_path = None
            replacement_completed = True

            self._inspect_database(active_database)
            restored_checksum = self._calculate_checksum(active_database)
            if restored_checksum != expected_checksum:
                raise ValueError("Post-restore checksum verification failed.")

            return WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.COMPLETED,
                operation="restore",
                artifact_path=str(Path(artifact_path.strip())),
                checksum=restored_checksum,
            )

        except Exception as error:
            failure_state = "Active database unchanged"

            if replacement_completed:
                if protective_path is None:
                    failure_state = (
                        "CRITICAL: replacement completed but no protective "
                        "database exists; manual recovery is required"
                    )
                else:
                    rollback_staging = None
                    try:
                        rollback_staging = self._create_temporary_database_path(
                            self.database_path.parent,
                            ".workflow-rollback-staging-",
                        )
                        self._copy_database(protective_path, rollback_staging)
                        self._inspect_database(rollback_staging)

                        if (
                            self._calculate_checksum(rollback_staging)
                            != protective_checksum
                        ):
                            raise ValueError(
                                "Rollback staging checksum verification failed."
                            )

                        os.replace(rollback_staging, self.database_path)
                        rollback_staging = None

                        self._inspect_database(self.database_path)
                        if (
                            self._calculate_checksum(self.database_path)
                            != protective_checksum
                        ):
                            raise ValueError(
                                "Rolled-back database checksum verification failed."
                            )

                        failure_state = (
                            "Restore failed; active database successfully rolled back"
                        )

                    except Exception as rollback_error:
                        failure_state = (
                            "CRITICAL: rollback failed; active database state "
                            "requires manual recovery. Protective backup retained. "
                            f"Rollback error: {type(rollback_error).__name__}: "
                            f"{rollback_error}"
                        )
                    finally:
                        if rollback_staging is not None:
                            rollback_staging.unlink(missing_ok=True)

            return WorkflowDatabaseBackupResult(
                status=WorkflowDatabaseBackupStatus.FAILED,
                operation="restore",
                artifact_path=(
                    artifact_path.strip()
                    if isinstance(artifact_path, str) and artifact_path.strip()
                    else None
                ),
                error=f"{failure_state}. {type(error).__name__}: {error}",
            )

        finally:
            if staging_path is not None:
                staging_path.unlink(missing_ok=True)
            if protective_path is not None and not replacement_completed:
                protective_path.unlink(missing_ok=True)

    @staticmethod
    def _create_temporary_database_path(parent: Path, prefix: str) -> Path:
        """Create a unique empty database path on the target filesystem."""
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=prefix,
            suffix=".db",
            dir=parent,
        )
        os.close(descriptor)
        return Path(temporary_name)

    @staticmethod
    def _copy_database(source_path: Path, destination_path: Path) -> None:
        """Create a consistent SQLite snapshot with the Online Backup API."""
        source_uri = f"{source_path.resolve().as_uri()}?mode=ro"
        with closing(sqlite3.connect(source_uri, uri=True)) as source_connection:
            with closing(sqlite3.connect(destination_path)) as destination_connection:
                source_connection.backup(destination_connection)
                destination_connection.commit()

    @staticmethod
    def _assert_no_sqlite_sidecars(database_path: Path) -> None:
        """Fail closed when SQLite journal or WAL sidecars remain present."""
        sidecars = tuple(
            Path(f"{database_path}{suffix}")
            for suffix in ("-journal", "-wal", "-shm")
        )
        existing = [path.name for path in sidecars if path.exists()]
        if existing:
            raise RuntimeError(
                "SQLite sidecar files must be safely resolved before restore: "
                + ", ".join(existing)
            )

    @classmethod
    def _validate_manifest_metadata(cls, manifest: dict) -> None:
        """Reject malformed or unsupported backup manifest metadata."""
        format_version = manifest.get("format_version")
        if (
            isinstance(format_version, bool)
            or not isinstance(format_version, int)
            or format_version != cls.FORMAT_VERSION
        ):
            raise ValueError("Unsupported backup manifest format.")

        created_at = manifest.get("created_at")
        if not isinstance(created_at, str) or not created_at.strip():
            raise ValueError("Backup creation timestamp is invalid.")

        try:
            timestamp = datetime.fromisoformat(created_at)
        except ValueError as error:
            raise ValueError("Backup creation timestamp is invalid.") from error

        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Backup creation timestamp must include a timezone.")

        for field in ("source_database", "sqlite_version"):
            value = manifest.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Backup manifest field '{field}' is invalid.")

        for field in ("schema_version", "file_size"):
            value = manifest.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"Backup manifest field '{field}' is invalid.")

        checksum = manifest.get("sha256")
        if (
            not isinstance(checksum, str)
            or len(checksum) != 64
            or any(character not in "0123456789abcdef" for character in checksum)
        ):
            raise ValueError("Backup SHA-256 metadata is invalid.")

        validation = manifest.get("validation")
        if not isinstance(validation, dict):
            raise ValueError("Backup validation metadata is missing.")

        if validation.get("integrity_check") != "ok":
            raise ValueError("Backup integrity metadata is invalid.")

        foreign_key_violations = validation.get("foreign_key_violations")
        if (
            isinstance(foreign_key_violations, bool)
            or not isinstance(foreign_key_violations, int)
            or foreign_key_violations != 0
        ):
            raise ValueError("Backup foreign key metadata is invalid.")

    @classmethod
    def _inspect_database(cls, database_path: Path) -> dict[str, int]:
        """Verify SQLite integrity, foreign keys, and required tables."""
        database_uri = f"{database_path.resolve().as_uri()}?mode=ro"

        with closing(
            sqlite3.connect(database_uri, uri=True)
        ) as connection:
            integrity_result = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()

            if integrity_result is None or integrity_result[0] != "ok":
                raise ValueError("SQLite integrity check failed.")

            foreign_key_violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if foreign_key_violations:
                raise ValueError("SQLite foreign key check failed.")

            schema_version = SQLiteWorkflowSchemaInspector.inspect(
                connection
            )

            has_workflow_tables = connection.execute(
                """
                SELECT 1
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
                LIMIT 1
                """
            ).fetchone()

            if has_workflow_tables is None:
                raise ValueError(
                    "An empty database cannot be used as a workflow backup."
                )

        return {"schema_version": schema_version}

    @staticmethod
    def _calculate_checksum(database_path: Path) -> str:
        """Calculate a SHA-256 checksum without loading the whole file."""
        digest = hashlib.sha256()

        with database_path.open("rb") as database_file:
            for chunk in iter(lambda: database_file.read(1024 * 1024), b""):
                digest.update(chunk)

        return digest.hexdigest()

    @staticmethod
    def _remove_temporary_directory(path: Path) -> None:
        """Remove an unpublished temporary backup directory."""
        import shutil

        shutil.rmtree(path, ignore_errors=True)

    @staticmethod
    def _failed_result(
        operation: str,
        error: Exception,
    ) -> WorkflowDatabaseBackupResult:
        """Create a sanitized failure result."""
        return WorkflowDatabaseBackupResult(
            status=WorkflowDatabaseBackupStatus.FAILED,
            operation=operation,
            error=f"{type(error).__name__}: {error}",
        )
