"""Adapt application observability events to Python standard logging."""

import logging
from collections.abc import Mapping


class StandardLoggingAdapter:
    """Write structured application events through a standard logger."""

    def __init__(self, logger: logging.Logger | None = None) -> None:
        if logger is not None and not callable(getattr(logger, "info", None)):
            raise TypeError("Logger must provide a callable info method.")

        self._logger = (
            logger
            if logger is not None
            else logging.getLogger("app.observability")
        )

    def log_event(
        self,
        event: str,
        fields: Mapping[str, object] | None = None,
    ) -> None:
        """Emit one event without serializing arbitrary field values."""
        if not isinstance(event, str) or not event.strip():
            raise ValueError("Event name must be a non-empty string.")

        if fields is not None and not isinstance(fields, Mapping):
            raise TypeError("Event fields must be a mapping or None.")

        self._logger.info(
            event,
            extra={
                "event_name": event,
                "event_fields": dict(fields or {}),
            },
        )
