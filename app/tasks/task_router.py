"""Provide deterministic business task routing."""

from app.core.agent_registry import AgentRegistry
from app.tasks.task_plan import TaskPlan
from app.tasks.task_route import TaskRoute


class TaskRouter:
    """Select an available Agent from a task plan."""

    def __init__(self, agent_registry: AgentRegistry) -> None:
        """Initialize the router with an AgentRegistry."""
        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("Agent registry must be an AgentRegistry instance.")

        self._agent_registry = agent_registry

    def route(self, plan: TaskPlan) -> TaskRoute:
        """Select the first available Agent from the candidate plan."""
        if not isinstance(plan, TaskPlan):
            raise TypeError("Plan must be a TaskPlan instance.")

        for candidate in plan.candidates:
            agent = self._agent_registry.get(candidate.agent_id)

            if agent is not None:
                return TaskRoute(
                    task_id=plan.task_id,
                    agent_id=candidate.agent_id,
                )

        return TaskRoute(
            task_id=plan.task_id,
            agent_id=None,
        )
