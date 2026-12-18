"""Coordinate workflow execution and exclusive maintenance access."""

import math
import time
from contextlib import contextmanager
from threading import Condition
from typing import Iterator

from app.application.workflow_maintenance_lease import (
    WorkflowMaintenanceLease,
)


class WorkflowMaintenanceCoordinator:
    """Coordinate workflow admission and exclusive maintenance leases."""

    def __init__(self) -> None:
        self._condition = Condition()
        self._active_workflows = 0
        self._waiting_maintenance = 0
        self._maintenance_token: object | None = None

    @staticmethod
    def _validate_timeout(timeout: float | None) -> None:
        """Validate an optional non-negative timeout."""
        if timeout is None:
            return

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout < 0
        ):
            raise ValueError("Timeout must be a finite non-negative number.")

    @staticmethod
    def _remaining_time(
        deadline: float | None,
    ) -> float | None:
        """Calculate remaining time until a monotonic deadline."""
        if deadline is None:
            return None
        return max(0.0, deadline - time.monotonic())

    @contextmanager
    def workflow_execution(
        self,
        timeout: float | None = None,
    ) -> Iterator[None]:
        """Register an active workflow until its execution scope finishes."""
        self._validate_timeout(timeout)
        deadline = None if timeout is None else time.monotonic() + timeout

        with self._condition:
            while (
                self._maintenance_token is not None
                or self._waiting_maintenance > 0
            ):
                remaining = self._remaining_time(deadline)
                if remaining == 0:
                    raise TimeoutError(
                        "Timed out waiting for workflow execution admission."
                    )
                self._condition.wait(remaining)

            self._active_workflows += 1

        try:
            yield
        finally:
            with self._condition:
                self._active_workflows -= 1
                self._condition.notify_all()

    def acquire_maintenance(
        self,
        timeout: float | None = None,
    ) -> WorkflowMaintenanceLease:
        """Wait for active workflows and acquire exclusive maintenance."""
        self._validate_timeout(timeout)
        deadline = None if timeout is None else time.monotonic() + timeout

        with self._condition:
            self._waiting_maintenance += 1

            try:
                while (
                    self._maintenance_token is not None
                    or self._active_workflows > 0
                ):
                    remaining = self._remaining_time(deadline)
                    if remaining == 0:
                        raise TimeoutError(
                            "Timed out waiting for exclusive maintenance access."
                        )
                    self._condition.wait(remaining)

                token = object()
                self._maintenance_token = token

                return WorkflowMaintenanceLease(self, token)
            finally:
                self._waiting_maintenance -= 1
                self._condition.notify_all()

    def _assert_maintenance_active(self, token: object) -> None:
        """Verify that the supplied token owns the active maintenance lock."""
        with self._condition:
            if self._maintenance_token is not token:
                raise RuntimeError(
                    "Maintenance authorization is not active."
                )

    def _release_maintenance(self, token: object) -> None:
        """Release maintenance only when the supplied token owns the lease."""
        with self._condition:
            if self._maintenance_token is not token:
                raise RuntimeError(
                    "Maintenance lease does not own the active maintenance lock."
                )

            self._maintenance_token = None
            self._condition.notify_all()
