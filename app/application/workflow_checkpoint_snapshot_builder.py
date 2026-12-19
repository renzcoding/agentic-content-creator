"""Build defensive JSON-compatible snapshots from workflow contexts."""

import math

from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_plan import TaskPlan, TaskPlanCandidate
from app.workflows.content_workflow_result import ContentWorkflowResult
from app.workflows.workflow_context import WorkflowContext


class WorkflowCheckpointSnapshotBuilder:
    """Create complete, defensive checkpoint payloads from workflow contexts."""

    def build(self, context: WorkflowContext) -> dict[str, object]:
        """Return an all-or-nothing snapshot of the three context mappings."""
        if not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        return {
            "inputs": self._project_value(context.inputs, "inputs", set()),
            "artifacts": self._project_value(
                context.artifacts, "artifacts", set()
            ),
            "metadata": self._project_value(
                context.metadata, "metadata", set()
            ),
        }

    @classmethod
    def _project_value(
        cls,
        value: object,
        path: str,
        active_containers: set[int],
    ) -> object:
        """Project approved values into independent JSON-compatible structures."""
        if value is None or type(value) in (str, bool, int):
            return value

        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError(
                    f"{path} cannot contain a non-finite number."
                )
            return value

        if type(value) is TaskPlan:
            if any(
                type(candidate) is not TaskPlanCandidate
                for candidate in value.candidates
            ):
                raise TypeError(
                    f"{path} contains an unsupported TaskPlanCandidate subtype."
                )

            projected = {
                "task_id": value.task_id,
                "required_capability_ids": list(
                    value.required_capability_ids
                ),
                "candidates": [
                    {
                        "agent_id": candidate.agent_id,
                        "matched_capability_ids": list(
                            candidate.matched_capability_ids
                        ),
                    }
                    for candidate in value.candidates
                ],
                "is_feasible": value.is_feasible,
            }
            return cls._project_value(
                projected, path, active_containers
            )

        if type(value) is TaskExecutionResult:
            projected = {
                "task_id": value.task_id,
                "agent_id": value.agent_id,
                "status": value.status.value,
                "result": value.result,
                "error": value.error,
            }
            return cls._project_value(
                projected, path, active_containers
            )

        if type(value) is ContentWorkflowResult:
            projected = {
                "status": value.status.value,
                "output_path": value.output_path,
                "quality_issues": list(value.quality_issues),
            }
            return cls._project_value(
                projected, path, active_containers
            )

        if type(value) not in (dict, list):
            raise TypeError(
                f"{path} contains an unsupported JSON value: "
                f"{type(value).__name__}."
            )

        container_id = id(value)
        if container_id in active_containers:
            raise ValueError(f"{path} contains a circular reference.")

        active_containers.add(container_id)
        try:
            if type(value) is dict:
                result = {}
                for key, item in value.items():
                    if type(key) is not str:
                        raise ValueError(
                            f"{path} contains a non-string object key."
                        )
                    if not key:
                        raise ValueError(
                            f"{path} contains an empty object key."
                        )
                    result[key] = cls._project_value(
                        item,
                        f"{path}.{key}",
                        active_containers,
                    )
                return result

            return [
                cls._project_value(
                    item,
                    f"{path}[{index}]",
                    active_containers,
                )
                for index, item in enumerate(value)
            ]
        finally:
            active_containers.remove(container_id)
