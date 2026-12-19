"""Immutable domain model for workflow execution checkpoints."""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4


@dataclass(frozen=True, init=False)
class WorkflowCheckpoint:
    """Represent an immutable checkpoint within one execution attempt."""

    SUPPORTED_SCHEMA_VERSIONS = frozenset({1})

    checkpoint_id: str
    execution_id: str
    stage_order: int
    stage_name: str
    checkpoint_sequence: int
    schema_version: int
    created_at: datetime
    _payload_json: str

    def __init__(
        self,
        execution_id: str,
        stage_order: int,
        stage_name: str,
        checkpoint_sequence: int,
        schema_version: int,
        payload: dict,
        created_at: datetime,
        checkpoint_id: str | None = None,
    ) -> None:
        """Validate and store a defensive JSON snapshot."""
        object.__setattr__(
            self,
            "checkpoint_id",
            self._validate_uuid(
                str(uuid4()) if checkpoint_id is None else checkpoint_id,
                "checkpoint_id",
            ),
        )
        object.__setattr__(
            self,
            "execution_id",
            self._validate_uuid(execution_id, "execution_id"),
        )
        self._validate_positive_integer(stage_order, "stage_order")
        self._validate_positive_integer(
            checkpoint_sequence,
            "checkpoint_sequence",
        )
        self._validate_positive_integer(schema_version, "schema_version")

        if schema_version not in self.SUPPORTED_SCHEMA_VERSIONS:
            raise ValueError("Unsupported checkpoint payload schema version.")

        if not isinstance(stage_name, str):
            raise TypeError("stage_name must be a string.")

        normalized_stage_name = stage_name.strip()
        if not normalized_stage_name:
            raise ValueError("stage_name cannot be empty.")

        if not isinstance(created_at, datetime):
            raise TypeError("created_at must be a datetime.")

        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware.")

        payload_json = self._serialize_payload(payload)

        object.__setattr__(self, "stage_order", stage_order)
        object.__setattr__(self, "stage_name", normalized_stage_name)
        object.__setattr__(
            self,
            "checkpoint_sequence",
            checkpoint_sequence,
        )
        object.__setattr__(self, "schema_version", schema_version)
        object.__setattr__(self, "created_at", created_at)
        object.__setattr__(self, "_payload_json", payload_json)

    @property
    def payload_json(self) -> str:
        """Return the canonical serialized payload."""
        return self._payload_json

    @property
    def payload(self) -> dict:
        """Return a fresh payload copy for every access."""
        return json.loads(self._payload_json)

    @staticmethod
    def _validate_uuid(value: str, name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a valid UUID v4.")

        try:
            parsed = UUID(value)
        except (ValueError, TypeError, AttributeError):
            raise ValueError(f"{name} must be a valid UUID v4.") from None

        if parsed.version != 4:
            raise ValueError(f"{name} must be a valid UUID v4.")

        return str(parsed)

    @staticmethod
    def _validate_positive_integer(value: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer.")

        if value <= 0:
            raise ValueError(f"{name} must be positive.")

    @classmethod
    def _serialize_payload(cls, payload: dict) -> str:
        if not isinstance(payload, dict):
            raise TypeError("payload must be a JSON object.")

        cls._validate_json_value(payload)

        try:
            return json.dumps(
                payload,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("payload must contain valid JSON values.") from error

    @classmethod
    def _validate_json_value(cls, value) -> None:
        if value is None or isinstance(value, (str, bool, int)):
            return

        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("payload cannot contain non-finite numbers.")
            return

        if isinstance(value, list):
            for item in value:
                cls._validate_json_value(item)
            return

        if isinstance(value, dict):
            for key, item in value.items():
                if not isinstance(key, str):
                    raise ValueError("payload object keys must be strings.")
                cls._validate_json_value(item)
            return

        raise TypeError("payload contains an unsupported JSON value.")
