"""Define immutable idempotency operation records."""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)


@dataclass(frozen=True, init=False)
class IdempotencyOperation:
    """Represent one durable logical operation and its outcome."""

    operation_id: str
    scope: str
    operation_type: str
    idempotency_key: str
    request_fingerprint: str
    status: IdempotencyOperationStatus
    created_at: datetime
    updated_at: datetime
    _result_payload_json: str | None
    error: str | None

    def __init__(
        self,
        scope: str,
        operation_type: str,
        idempotency_key: str,
        request_fingerprint: str,
        status: IdempotencyOperationStatus,
        created_at: datetime,
        updated_at: datetime,
        result_payload: dict | None = None,
        error: str | None = None,
        operation_id: str | None = None,
    ) -> None:
        object.__setattr__(
            self,
            "operation_id",
            self._validate_uuid(
                str(uuid4()) if operation_id is None else operation_id
            ),
        )

        object.__setattr__(self, "scope", self._validate_text(scope, "scope"))
        object.__setattr__(
            self,
            "operation_type",
            self._validate_text(operation_type, "operation_type"),
        )
        object.__setattr__(
            self,
            "idempotency_key",
            self._validate_text(idempotency_key, "idempotency_key"),
        )
        object.__setattr__(
            self,
            "request_fingerprint",
            self._validate_fingerprint(request_fingerprint),
        )

        if not isinstance(status, IdempotencyOperationStatus):
            raise TypeError("status must be an IdempotencyOperationStatus.")

        self._validate_datetime(created_at, "created_at")
        self._validate_datetime(updated_at, "updated_at")

        if updated_at < created_at:
            raise ValueError("updated_at cannot precede created_at.")

        if result_payload is not None and type(result_payload) is not dict:
            raise TypeError("result_payload must be a dictionary or None.")

        payload_json = (
            None
            if result_payload is None
            else self._serialize_payload(result_payload)
        )

        if error is not None:
            if not isinstance(error, str) or not error.strip():
                raise ValueError("error must be a non-empty string or None.")
            error = error.strip()

        self._validate_status_fields(status, payload_json, error)

        object.__setattr__(self, "status", status)
        object.__setattr__(self, "created_at", created_at)
        object.__setattr__(self, "updated_at", updated_at)
        object.__setattr__(self, "_result_payload_json", payload_json)
        object.__setattr__(self, "error", error)

    @property
    def result_payload(self) -> dict | None:
        """Return a fresh copy of the persisted result payload."""
        if self._result_payload_json is None:
            return None
        return json.loads(self._result_payload_json)

    @staticmethod
    def _validate_text(value: str, name: str) -> str:
        if not isinstance(value, str):
            raise TypeError(f"{name} must be a string.")
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{name} cannot be empty.")
        return normalized

    @staticmethod
    def _validate_uuid(value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("operation_id must be a valid UUID v4.")
        try:
            parsed = UUID(value)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("operation_id must be a valid UUID v4.") from None
        if parsed.version != 4:
            raise ValueError("operation_id must be a valid UUID v4.")
        return str(parsed)

    @staticmethod
    def _validate_fingerprint(value: str) -> str:
        if not isinstance(value, str):
            raise TypeError("request_fingerprint must be a string.")
        if (
            len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise ValueError("request_fingerprint must be a lowercase SHA-256 digest.")
        return value

    @staticmethod
    def _validate_datetime(value: datetime, name: str) -> None:
        if not isinstance(value, datetime):
            raise TypeError(f"{name} must be a datetime.")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{name} must be timezone-aware.")

    @classmethod
    def _serialize_payload(cls, payload: dict) -> str:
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
            raise ValueError("result_payload must contain valid JSON values.") from error

    @classmethod
    def _validate_json_value(cls, value) -> None:
        if value is None or type(value) in (str, bool, int):
            return
        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError("result_payload cannot contain non-finite numbers.")
            return
        if type(value) is list:
            for item in value:
                cls._validate_json_value(item)
            return
        if type(value) is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError("result_payload object keys must be strings.")
                cls._validate_json_value(item)
            return
        raise TypeError("result_payload contains an unsupported JSON value.")

    @staticmethod
    def _validate_status_fields(
        status: IdempotencyOperationStatus,
        payload_json: str | None,
        error: str | None,
    ) -> None:
        if status is IdempotencyOperationStatus.PENDING:
            if payload_json is not None or error is not None:
                raise ValueError("PENDING operations cannot contain an outcome.")
        elif status is IdempotencyOperationStatus.SUCCEEDED:
            if error is not None:
                raise ValueError("SUCCEEDED operations cannot contain an error.")
        elif status in (
            IdempotencyOperationStatus.FAILED,
            IdempotencyOperationStatus.UNKNOWN,
        ):
            if error is None:
                raise ValueError(f"{status.value} operations require an error.")
            if payload_json is not None:
                raise ValueError(f"{status.value} operations cannot contain a result.")
