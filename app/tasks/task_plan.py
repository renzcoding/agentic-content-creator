"""Provide immutable task planning result models."""

from dataclasses import dataclass


def _validate_identifier(value: str, label: str) -> None:
    """Validate a non-empty string identifier."""
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string.")

    if not value.strip():
        raise ValueError(f"{label} must not be empty.")


def _validate_identifier_tuple(
    values: tuple[str, ...],
    label: str,
    allow_empty: bool = False,
) -> None:
    """Validate an immutable tuple of unique string identifiers."""
    if not isinstance(values, tuple):
        raise TypeError(f"{label} must be a tuple.")

    if not values and not allow_empty:
        raise ValueError(f"{label} must not be empty.")

    seen = set()

    for value in values:
        _validate_identifier(value, f"{label} item")

        if value in seen:
            raise ValueError(f"{label} must not contain duplicates.")

        seen.add(value)


@dataclass(frozen=True)
class TaskPlanCandidate:
    """Represent an Agent that satisfies all required capabilities."""

    agent_id: str
    matched_capability_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        """Validate candidate data after initialization."""
        _validate_identifier(self.agent_id, "Agent ID")
        _validate_identifier_tuple(
            self.matched_capability_ids,
            "Matched capability IDs",
        )


@dataclass(frozen=True)
class TaskPlan:
    """Represent the candidate Agents identified for a business task."""

    task_id: str
    required_capability_ids: tuple[str, ...]
    candidates: tuple[TaskPlanCandidate, ...]

    def __post_init__(self) -> None:
        """Validate task plan data after initialization."""
        _validate_identifier(self.task_id, "Task ID")
        _validate_identifier_tuple(
            self.required_capability_ids,
            "Required capability IDs",
        )

        if not isinstance(self.candidates, tuple):
            raise TypeError("Candidates must be a tuple.")

        if not all(
            isinstance(candidate, TaskPlanCandidate)
            for candidate in self.candidates
        ):
            raise TypeError(
                "Every candidate must be a TaskPlanCandidate."
            )

    @property
    def is_feasible(self) -> bool:
        """Return whether at least one eligible Agent was found."""
        return bool(self.candidates)
