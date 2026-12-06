"""Expose application composition components."""

from app.application.task_application_service import TaskApplicationService

from app.application.application_container import (
    ApplicationContainer,
    create_application_container,
)

__all__ = [
    "ApplicationContainer",
    "TaskApplicationService",
    "create_application_container",
]
