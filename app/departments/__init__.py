"""Provide Department entities and registries."""

from app.departments.base_department import BaseDepartment
from app.departments.department_registry import DepartmentRegistry

__all__ = [
    "BaseDepartment",
    "DepartmentRegistry",
]
