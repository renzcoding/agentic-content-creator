from app.divisions.base_division import BaseDivision


class DivisionRegistry:
    """Own Division registration, lookup, and Agent reference validation."""

    def __init__(self) -> None:
        """Initialize an empty Division registry."""
        self._divisions: dict[str, BaseDivision] = {}
        self._department_registries: list[object] = []

    def register_department_registry(self, registry: object) -> None:
        """Register a Department registry for ownership checks."""
        if not callable(getattr(registry, "is_division_assigned", None)):
            raise TypeError(
                "Department registry must provide is_division_assigned()."
            )

        if registry not in self._department_registries:
            self._department_registries.append(registry)

    def is_division_assigned(self, division_id: str) -> bool:
        """Check whether a Division belongs to a Department."""
        normalized_id = self._validate_division_id(division_id)
        return any(
            registry.is_division_assigned(normalized_id)
            for registry in self._department_registries
        )

    def register(self, division: BaseDivision) -> None:
        """Register a Division and reject duplicate identifiers."""
        if not isinstance(division, BaseDivision):
            raise TypeError("Expected a BaseDivision instance.")

        if division.division_id in self._divisions:
            raise ValueError("Division ID is already registered.")

        self._divisions[division.division_id] = division

    @staticmethod
    def _validate_division_id(division_id: str) -> str:
        """Validate and normalize a Division identifier."""
        if not isinstance(division_id, str):
            raise TypeError("Division ID must be a string.")

        normalized_id = division_id.strip()
        if not normalized_id:
            raise ValueError("Division ID must not be empty.")

        return normalized_id

    def get(self, division_id: str) -> BaseDivision | None:
        """Retrieve a Division by its stable identifier."""
        normalized_id = self._validate_division_id(division_id)
        return self._divisions.get(normalized_id)

    def list_divisions(self) -> list[BaseDivision]:
        """Return registered Divisions in registration order."""
        return list(self._divisions.values())

    def unregister(self, division_id: str) -> BaseDivision | None:
        """Unregister an empty Division without removing its Agents."""
        normalized_id = self._validate_division_id(division_id)
        division = self._divisions.get(normalized_id)

        if division is None:
            return None

        if division.agent_ids:
            raise ValueError(
                "Division still has registered Agents."
            )

        if self.is_division_assigned(normalized_id):
            raise ValueError(
                "Division is still assigned to a Department."
            )

        if division.division_head_agent_id is not None:
            raise ValueError(
                "Division still has an assigned Division Head."
            )

        return self._divisions.pop(normalized_id)

    def validate_agent_references(self, agent_ids: set[str]) -> None:
        """Ensure all Division members and heads reference known Agents."""
        if not isinstance(agent_ids, set):
            raise TypeError("Agent IDs must be provided as a set.")

        if any(not isinstance(agent_id, str) for agent_id in agent_ids):
            raise TypeError("Agent IDs must contain only strings.")

        if any(not agent_id.strip() for agent_id in agent_ids):
            raise ValueError("Agent IDs must not contain empty strings.")

        for division in self._divisions.values():
            for agent_id in division.agent_ids:
                if agent_id not in agent_ids:
                    raise ValueError(
                        f"Division '{division.division_id}' references "
                        f"unknown Agent '{agent_id}'."
                    )

            division_head_agent_id = division.division_head_agent_id
            if (
                division_head_agent_id is not None
                and division_head_agent_id not in agent_ids
            ):
                raise ValueError(
                    f"Division '{division.division_id}' references "
                    f"unknown Division Head Agent '{division_head_agent_id}'."
                )
