"""Test the application observability logging boundary and adapter."""

import logging
import unittest

from app.application.ports.workflow_observability_logger import (
    WorkflowObservabilityLogger,
)
from app.infrastructure.observability.standard_logging_adapter import (
    StandardLoggingAdapter,
)


class RecordingLogger:
    """Capture standard logging calls without configuring global handlers."""

    def __init__(self):
        self.calls = []

    def info(self, message, *, extra):
        self.calls.append((message, extra))


class TestWorkflowObservabilityLogger(unittest.TestCase):
    def test_port_is_runtime_checkable(self):
        class FakeObservabilityLogger:
            def log_event(self, event, fields=None):
                pass

        self.assertIsInstance(
            FakeObservabilityLogger(),
            WorkflowObservabilityLogger,
        )

    def test_standard_adapter_emits_structured_fields(self):
        logger = RecordingLogger()
        adapter = StandardLoggingAdapter(logger)
        fields = {
            "component": "workflow",
            "workflow_id": "workflow-123",
            "duration_ms": 12.5,
        }

        adapter.log_event("workflow.completed", fields)

        self.assertEqual(len(logger.calls), 1)
        message, extra = logger.calls[0]
        self.assertEqual(message, "workflow.completed")
        self.assertEqual(extra["event_name"], "workflow.completed")
        self.assertEqual(extra["event_fields"], fields)
        self.assertIsNot(extra["event_fields"], fields)

    def test_standard_adapter_uses_application_logger_by_default(self):
        adapter = StandardLoggingAdapter()

        self.assertIsInstance(adapter._logger, logging.Logger)
        self.assertEqual(adapter._logger.name, "app.observability")

    def test_rejects_logger_without_info_method(self):
        with self.assertRaises(TypeError):
            StandardLoggingAdapter(object())

    def test_rejects_empty_event_name(self):
        adapter = StandardLoggingAdapter(RecordingLogger())

        for event in ("", "   ", None):
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    adapter.log_event(event)

    def test_rejects_non_mapping_fields(self):
        adapter = StandardLoggingAdapter(RecordingLogger())

        with self.assertRaises(TypeError):
            adapter.log_event("workflow.started", ["unsafe"])


if __name__ == "__main__":
    unittest.main()
