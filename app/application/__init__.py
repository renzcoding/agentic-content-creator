"""Expose application composition components."""

from app.application.application_container import (
    ApplicationContainer,
    create_application_container,
)

__all__ = [
    "ApplicationContainer",
    "create_application_container",
]
