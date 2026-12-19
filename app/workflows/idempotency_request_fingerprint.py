"""Build deterministic fingerprints for JSON-compatible requests."""

import hashlib
import json
import math


def create_request_fingerprint(request: dict) -> str:
    """Return a SHA-256 fingerprint of a canonical JSON request."""
    if type(request) is not dict:
        raise TypeError("request must be a dictionary.")

    _validate_json_value(request)

    try:
        canonical_json = json.dumps(
            request,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("request must contain valid JSON values.") from error

    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _validate_json_value(value) -> None:
    if value is None or type(value) in (str, bool, int):
        return

    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("request cannot contain non-finite numbers.")
        return

    if type(value) is list:
        for item in value:
            _validate_json_value(item)
        return

    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("request object keys must be strings.")
            _validate_json_value(item)
        return

    raise TypeError("request contains an unsupported JSON value.")
