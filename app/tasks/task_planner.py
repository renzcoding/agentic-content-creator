"""Plan eligible Agent candidates for business tasks."""

from collections.abc import Iterable

from app.core.agent_registry import AgentRegistry
from app.tasks.agent_capability_assignment_registry import (
    AgentCapabilityAssignmentRegistry,
)
from app.tasks.agent_capability_registry import AgentCapabilityRegistry
from app.tasks.business_task import BusinessTask
from app.tasks.task_plan import TaskPlan, TaskPlanCandidate


class TaskPlanner:
    """Identify Agents that satisfy a task's required capabilities."""

    def __init__(
        self,
        agent_registry: AgentRegistry,
        capability_registry: AgentCapabilityRegistry,
        assignment_registry: AgentCapabilityAssignmentRegistry,
    ) -> None:
        """Initialize the planner with consistent registry dependencies."""
        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("Agent registry must be an AgentRegistry.")

        if not isinstance(capability_registry, AgentCapabilityRegistry):
            raise TypeError(
                "Capability registry must be an AgentCapabilityRegistry."
            )

        if not isinstance(
            assignment_registry,
            AgentCapabilityAssignmentRegistry,
        ):
            raise TypeError(
                "Assignment registry must be an "
                "AgentCapabilityAssignmentRegistry."
            )

        if assignment_registry.agent_registry is not agent_registry:
            raise ValueError(
                "Assignment registry must use the supplied Agent registry."
            )

        if (
            assignment_registry.capability_registry
            is not capability_registry
        ):
            raise ValueError(
                "Assignment registry must use the supplied capability "
                "registry."
            )

        self._agent_registry = agent_registry
        self._capability_registry = capability_registry
        self._assignment_registry = assignment_registry

    @staticmethod
    def _normalize_required_capability_ids(
        capability_ids: Iterable[str],
    ) -> tuple[str, ...]:
        """Validate and normalize required capability identifiers."""
        if isinstance(capability_ids, (str, bytes)):
            raise TypeError(
                "Required capability IDs must be an iterable of strings."
            )

        try:
            iterator = iter(capability_ids)
        except TypeError:
            raise TypeError(
                "Required capability IDs must be iterable."
            ) from None

        normalized_ids = []
        seen_ids = set()

        for capability_id in iterator:
            if not isinstance(capability_id, str):
                raise TypeError("Capability IDs must be strings.")

            normalized_id = capability_id.strip()

            if not normalized_id:
                raise ValueError("Capability IDs must not be empty.")

            if normalized_id in seen_ids:
                raise ValueError(
                    f"Duplicate required capability ID: '{normalized_id}'."
                )

            seen_ids.add(normalized_id)
            normalized_ids.append(normalized_id)

        if not normalized_ids:
            raise ValueError(
                "At least one required capability ID must be provided."
            )

        return tuple(normalized_ids)

    def plan(
        self,
        task: BusinessTask,
        required_capability_ids: Iterable[str],
    ) -> TaskPlan:
        """Return registered Agents that have every required capability."""
        if not isinstance(task, BusinessTask):
            raise TypeError("Task must be a BusinessTask instance.")

        required_ids = self._normalize_required_capability_ids(
            required_capability_ids
        )

        for capability_id in required_ids:
            if self._capability_registry.get(capability_id) is None:
                raise ValueError(
                    f"Capability ID '{capability_id}' is not registered."
                )

        required_id_set = set(required_ids)
        candidates = []

        for agent in self._agent_registry.list_agents():
            assigned_ids = set(
                self._assignment_registry.get_capability_ids(
                    agent.agent_id
                )
            )

            if required_id_set.issubset(assigned_ids):
                candidates.append(
                    TaskPlanCandidate(
                        agent_id=agent.agent_id,
                        matched_capability_ids=required_ids,
                    )
                )

        return TaskPlan(
            task_id=task.task_id,
            required_capability_ids=required_ids,
            candidates=tuple(candidates),
        )
