"""Provide centralized Department registration."""

from app.departments.base_department import BaseDepartment
from app.divisions.division_registry import DivisionRegistry
from app.organizations.organization_registry import OrganizationRegistry


class DepartmentRegistry:
    """Register Departments and manage their Division ownership."""

    def __init__(
        self,
        organization_registry: OrganizationRegistry,
        division_registry: DivisionRegistry | None = None,
    ) -> None:
        """Initialize the Department registry."""
        if not isinstance(organization_registry, OrganizationRegistry):
            raise TypeError(
                "Organization registry must be an OrganizationRegistry."
            )

        self._organization_registry = organization_registry
        self._departments: dict[str, BaseDepartment] = {}
        self._division_registry: DivisionRegistry | None = None
        self._department_divisions: dict[str, set[str]] = {}
        self._division_departments: dict[str, str] = {}

        self._organization_registry.register_department_registry(self)

        if division_registry is not None:
            self.register_division_registry(division_registry)

    @property
    def division_registry(self) -> DivisionRegistry | None:
        """Return the connected DivisionRegistry, if configured."""
        return self._division_registry

    def register_division_registry(
        self,
        registry: DivisionRegistry,
    ) -> None:
        """Connect a DivisionRegistry for ownership management."""
        if not isinstance(registry, DivisionRegistry):
            raise TypeError(
                "Division registry must be a DivisionRegistry."
            )

        if (
            self._division_registry is not None
            and self._division_registry is not registry
        ):
            raise ValueError(
                "DepartmentRegistry is already connected to another "
                "DivisionRegistry."
            )

        self._division_registry = registry
        registry.register_department_registry(self)

    def assign_division(
        self,
        department_id: str,
        division_id: str,
    ) -> None:
        """Assign a registered Division to a registered Department."""
        self._validate_department_id(department_id)
        division_id = self._validate_division_id(division_id)

        if department_id not in self._departments:
            raise ValueError("Department is not registered.")

        if self._division_registry is None:
            raise ValueError(
                "DepartmentRegistry requires a DivisionRegistry "
                "to assign Divisions."
            )

        if self._division_registry.get(division_id) is None:
            raise ValueError("Division is not registered.")

        if self._division_registry.is_division_assigned(division_id):
            raise ValueError(
                "Division is already assigned to a Department."
            )

        self._department_divisions.setdefault(
            department_id,
            set(),
        ).add(division_id)
        self._division_departments[division_id] = department_id

    def unregister_division(
        self,
        department_id: str,
        division_id: str,
    ):
        """Unregister an empty Division and remove its Department link."""
        self._validate_department_id(department_id)
        division_id = self._validate_division_id(division_id)

        if self._division_departments.get(division_id) != department_id:
            raise ValueError(
                "Division is not assigned to this Department."
            )

        if self._division_registry is None:
            raise ValueError("DivisionRegistry is not connected.")

        division = self._division_registry.get(division_id)
        if division is None:
            raise ValueError("Assigned Division is not registered.")

        # Keep the ownership link unless Division unregistration succeeds.
        self._department_divisions[department_id].remove(division_id)
        self._division_departments.pop(division_id)

        if not self._department_divisions[department_id]:
            self._department_divisions.pop(department_id)

        try:
            removed_division = self._division_registry.unregister(
                division_id
            )
        except Exception:
            self._department_divisions.setdefault(
                department_id,
                set(),
            ).add(division_id)
            self._division_departments[division_id] = department_id
            raise

        return removed_division

    def list_divisions(self, department_id: str) -> list[str]:
        """Return Division IDs assigned to a Department."""
        self._validate_department_id(department_id)

        if department_id not in self._departments:
            return []

        return sorted(
            self._department_divisions.get(department_id, set())
        )

    def is_division_assigned(self, division_id: str) -> bool:
        """Check whether this registry assigns a Division."""
        return division_id in self._division_departments

    def register(self, department: BaseDepartment) -> None:
        """Register a Department under an existing Organization."""
        if not isinstance(department, BaseDepartment):
            raise TypeError(
                "Department must be a BaseDepartment instance."
            )

        department_id = department.department_id

        if department_id in self._departments:
            raise ValueError(
                f"Department '{department_id}' is already registered."
            )

        if self._organization_registry.get(
            department.organization_id
        ) is None:
            raise ValueError(
                "Department Organization is not registered."
            )

        self._departments[department_id] = department

    def get(self, department_id: str) -> BaseDepartment | None:
        """Return a Department by identifier."""
        self._validate_department_id(department_id)
        return self._departments.get(department_id)

    def list_departments(
        self,
        organization_id: str | None = None,
    ) -> list[BaseDepartment]:
        """Return all Departments or those owned by an Organization."""
        if organization_id is None:
            return list(self._departments.values())

        if not isinstance(organization_id, str):
            raise TypeError("Organization ID must be a string.")

        if not organization_id.strip():
            raise ValueError("Organization ID must not be empty.")

        return [
            department
            for department in self._departments.values()
            if department.organization_id == organization_id
        ]

    def unregister(self, department_id: str) -> BaseDepartment | None:
        """Remove a Department only when it has no Divisions."""
        self._validate_department_id(department_id)

        if self._department_divisions.get(department_id):
            raise ValueError(
                "Department still has registered Divisions."
            )

        return self._departments.pop(department_id, None)

    @staticmethod
    def _validate_department_id(department_id: str) -> None:
        """Validate a Department identifier."""
        if not isinstance(department_id, str):
            raise TypeError("Department ID must be a string.")

        if not department_id.strip():
            raise ValueError("Department ID must not be empty.")

    @staticmethod
    def _validate_division_id(division_id: str) -> str:
        """Validate a Division identifier."""
        if not isinstance(division_id, str):
            raise TypeError("Division ID must be a string.")

        normalized_id = division_id.strip()
        if not normalized_id:
            raise ValueError("Division ID must not be empty.")

        return normalized_id
