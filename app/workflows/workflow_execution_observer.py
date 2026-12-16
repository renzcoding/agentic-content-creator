"""Define observer events emitted during workflow execution."""

from datetime import datetime
from typing import Protocol, runtime_checkable


@runtime_checkable
class WorkflowExecutionObserver(Protocol):
    """Observe workflow and stage lifecycle events."""

    def on_workflow_created(
        self,
        workflow_id: str,
        created_at: datetime,
    ) -> None:
        """Observe initial workflow creation."""

    def on_workflow_started(
        self,
        workflow_id: str,
        started_at: datetime,
    ) -> None:
        """Observe workflow execution start."""

    def on_stage_started(
        self,
        stage_name: str,
        stage_order: int,
        started_at: datetime,
    ) -> None:
        """Observe stage execution start."""

    def on_stage_completed(
        self,
        stage_name: str,
        stage_order: int,
        finished_at: datetime,
    ) -> None:
        """Observe successful stage completion."""

    def on_stage_failed(
        self,
        stage_name: str,
        stage_order: int,
        finished_at: datetime,
        error: str,
    ) -> None:
        """Observe stage execution failure."""

    def on_workflow_completed(
        self,
        workflow_id: str,
        finished_at: datetime,
    ) -> None:
        """Observe successful workflow completion."""

    def on_workflow_failed(
        self,
        workflow_id: str,
        finished_at: datetime,
        error: str,
    ) -> None:
        """Observe workflow execution failure."""
