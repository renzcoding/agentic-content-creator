"""Test workflow operational telemetry and observer composition."""

import unittest
from datetime import datetime, timezone

from app.application.observability.workflow_execution_observability_observer import (
    WorkflowExecutionObservabilityObserver,
)
from app.application.observability.workflow_execution_observer_composite import (
    WorkflowExecutionObserverComposite,
)


class FakeLogger:
    def __init__(self, failure=None):
        self.events = []
        self.failure = failure

    def log_event(self, event, fields=None):
        if self.failure is not None:
            raise self.failure
        self.events.append((event, dict(fields or {})))


class RecordingObserver:
    def __init__(self, calls=None, failing_callback=None, failure=None):
        self.calls = calls if calls is not None else []
        self.failing_callback = failing_callback
        self.failure = failure

    def _record(self, name, *args):
        self.calls.append((name, args))
        if name == self.failing_callback:
            raise self.failure

    def on_workflow_created(self, *args):
        self._record("on_workflow_created", *args)

    def on_workflow_started(self, *args):
        self._record("on_workflow_started", *args)

    def on_stage_started(self, *args):
        self._record("on_stage_started", *args)

    def on_stage_completed(self, *args):
        self._record("on_stage_completed", *args)

    def on_stage_failed(self, *args):
        self._record("on_stage_failed", *args)

    def on_workflow_completed(self, *args):
        self._record("on_workflow_completed", *args)

    def on_workflow_failed(self, *args):
        self._record("on_workflow_failed", *args)


class TestWorkflowExecutionObserverComposite(unittest.TestCase):
    def setUp(self):
        self.logger = FakeLogger()
        self.calls = []
        self.persistence = RecordingObserver(self.calls)
        self.telemetry = RecordingObserver(self.calls)
        self.composite = WorkflowExecutionObserverComposite(
            self.persistence,
            self.telemetry,
            self.logger,
        )

    def test_forwards_all_callbacks_once_in_order(self):
        timestamp = datetime.now(timezone.utc)
        callbacks = [
            ("on_workflow_created", ("workflow-1", timestamp)),
            ("on_workflow_started", ("workflow-1", timestamp)),
            ("on_stage_started", ("planning", 1, timestamp)),
            ("on_stage_completed", ("planning", 1, timestamp)),
            ("on_stage_failed", ("planning", 1, timestamp, "failure")),
            ("on_workflow_completed", ("workflow-1", timestamp)),
            ("on_workflow_failed", ("workflow-1", timestamp, "failure")),
        ]

        for name, args in callbacks:
            getattr(self.composite, name)(*args)

        self.assertEqual(len(self.calls), 14)
        for index, (name, _) in enumerate(callbacks):
            self.assertEqual(self.calls[index * 2][0], name)
            self.assertEqual(self.calls[index * 2 + 1][0], name)

    def test_persistence_failure_propagates_unchanged(self):
        failure = RuntimeError("persistence unavailable")
        self.persistence.failing_callback = "on_workflow_started"
        self.persistence.failure = failure

        with self.assertRaises(RuntimeError) as raised:
            self.composite.on_workflow_started("workflow-1", datetime.now(timezone.utc))

        self.assertIs(raised.exception, failure)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.logger.events, [])

    def test_telemetry_failure_is_isolated_and_reported(self):
        failure = ValueError("sensitive raw message")
        self.telemetry.failing_callback = "on_stage_started"
        self.telemetry.failure = failure

        self.composite.on_stage_started(
            "planning",
            1,
            datetime.now(timezone.utc),
        )
        self.composite.on_workflow_completed(
            "workflow-1",
            datetime.now(timezone.utc),
        )

        self.assertEqual(len(self.logger.events), 1)
        event, fields = self.logger.events[0]
        self.assertEqual(event, "observability.telemetry_failed")
        self.assertEqual(fields["callback"], "on_stage_started")
        self.assertEqual(fields["error_type"], "ValueError")
        self.assertNotIn("sensitive raw message", str(fields))
        self.assertEqual(len(self.calls), 4)

    def test_diagnostic_logger_failure_is_isolated(self):
        self.logger.failure = RuntimeError("logger unavailable")
        self.telemetry.failing_callback = "on_workflow_created"
        self.telemetry.failure = ValueError("telemetry unavailable")

        self.composite.on_workflow_created(
            "workflow-1",
            datetime.now(timezone.utc),
        )

        self.assertEqual(len(self.calls), 2)

    def test_rejects_invalid_observers_and_logger(self):
        with self.assertRaises(TypeError):
            WorkflowExecutionObserverComposite(
                object(),
                self.telemetry,
                self.logger,
            )


class TestWorkflowExecutionObservabilityObserver(unittest.TestCase):
    def test_emits_lifecycle_events_without_raw_error_messages(self):
        logger = FakeLogger()
        ticks = iter([10.0, 10.1, 10.4, 10.8, 11.0])
        observer = WorkflowExecutionObservabilityObserver(
            logger,
            monotonic_clock=lambda: next(ticks),
        )
        timestamp = datetime.now(timezone.utc)

        observer.on_workflow_created("workflow-1", timestamp)
        observer.on_workflow_started("workflow-1", timestamp)
        observer.on_stage_started("planning", 1, timestamp)
        observer.on_stage_completed("planning", 1, timestamp)
        observer.on_workflow_failed(
            "workflow-1",
            timestamp,
            "private error details",
        )

        names = [event for event, _ in logger.events]
        self.assertEqual(
            names,
            [
                "workflow.created",
                "workflow.started",
                "workflow.stage.started",
                "workflow.stage.completed",
                "workflow.failed",
            ],
        )

        stage_fields = logger.events[3][1]
        self.assertEqual(stage_fields["duration_ms"], 300.0)
        workflow_fields = logger.events[4][1]
        self.assertEqual(workflow_fields["duration_ms"], 800.0)
        self.assertEqual(workflow_fields["error_type"], "str")
        self.assertNotIn("private error details", str(logger.events))

    def test_stage_failure_emits_sanitized_error_type(self):
        logger = FakeLogger()
        ticks = iter([1.0, 1.2])
        observer = WorkflowExecutionObservabilityObserver(
            logger,
            monotonic_clock=lambda: next(ticks),
        )
        timestamp = datetime.now(timezone.utc)

        observer.on_stage_started("planning", 1, timestamp)
        observer.on_stage_failed(
            "planning",
            1,
            timestamp,
            RuntimeError("do not log this"),
        )

        event, fields = logger.events[-1]
        self.assertEqual(event, "workflow.stage.failed")
        self.assertEqual(fields["error_type"], "RuntimeError")
        self.assertEqual(fields["duration_ms"], 200.0)
        self.assertNotIn("do not log this", str(fields))

    def test_rejects_invalid_logger_and_clock(self):
        with self.assertRaises(TypeError):
            WorkflowExecutionObservabilityObserver(object())

        with self.assertRaises(TypeError):
            WorkflowExecutionObservabilityObserver(
                FakeLogger(),
                monotonic_clock=object(),
            )


class TestWorkflowClockFailureIsolation(unittest.TestCase):
    def _build_composite(self, observer):
        logger = FakeLogger()
        calls = []
        persistence = RecordingObserver(calls)
        composite = WorkflowExecutionObserverComposite(
            persistence,
            observer,
            logger,
        )
        return composite, calls, logger

    def test_monotonic_clock_failure_does_not_interrupt_persistence(self):
        def failing_clock():
            raise RuntimeError("Sensitive clock failure")

        observer_logger = FakeLogger()
        observer = WorkflowExecutionObservabilityObserver(
            observer_logger,
            monotonic_clock=failing_clock,
        )
        composite, calls, diagnostic_logger = self._build_composite(observer)

        composite.on_workflow_started(
            "workflow-1",
            datetime.now(timezone.utc),
        )

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "on_workflow_started")
        self.assertEqual(len(observer_logger.events), 0)
        self.assertEqual(len(diagnostic_logger.events), 1)

        event, fields = diagnostic_logger.events[0]
        self.assertEqual(event, "observability.telemetry_failed")
        self.assertEqual(fields["callback"], "on_workflow_started")
        self.assertEqual(fields["error_type"], "RuntimeError")
        self.assertNotIn("Sensitive clock failure", str(fields))

    def test_utc_clock_failure_does_not_interrupt_persistence(self):
        def failing_clock():
            raise RuntimeError("Sensitive UTC clock failure")

        observer_logger = FakeLogger()
        observer = WorkflowExecutionObservabilityObserver(
            observer_logger,
            utc_clock=failing_clock,
        )
        composite, calls, diagnostic_logger = self._build_composite(observer)

        composite.on_workflow_created(
            "workflow-1",
            datetime.now(timezone.utc),
        )

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "on_workflow_created")
        self.assertEqual(len(observer_logger.events), 0)
        self.assertEqual(len(diagnostic_logger.events), 1)

        event, fields = diagnostic_logger.events[0]
        self.assertEqual(event, "observability.telemetry_failed")
        self.assertEqual(fields["callback"], "on_workflow_created")
        self.assertEqual(fields["error_type"], "RuntimeError")
        self.assertNotIn("Sensitive UTC clock failure", str(fields))


if __name__ == "__main__":
    unittest.main()
