"""Test workflow checkpoint snapshot construction."""

import unittest
from dataclasses import dataclass

from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks.task_execution_status import TaskExecutionStatus
from app.tasks.task_plan import TaskPlan, TaskPlanCandidate
from app.workflows.content_workflow_result import (
    ContentWorkflowResult,
    ContentWorkflowStatus,
)

from app.application.workflow_checkpoint_snapshot_builder import (
    WorkflowCheckpointSnapshotBuilder,
)
from app.workflows.workflow_context import WorkflowContext


class TestWorkflowCheckpointSnapshotBuilder(unittest.TestCase):
    def setUp(self):
        self.builder = WorkflowCheckpointSnapshotBuilder()

    def test_builds_complete_snapshot_from_all_context_mappings(self):
        context = WorkflowContext(
            inputs={"topic": "AI", "options": [1, True, None]},
            artifacts={"result": {"status": "completed"}},
            metadata={"source": "test"},
        )

        snapshot = self.builder.build(context)

        self.assertEqual(
            snapshot,
            {
                "inputs": {
                    "topic": "AI",
                    "options": [1, True, None],
                },
                "artifacts": {
                    "result": {"status": "completed"},
                },
                "metadata": {"source": "test"},
            },
        )

    def test_snapshot_is_independent_of_nested_context_mutations(self):
        context = WorkflowContext(
            inputs={"options": {"tags": ["first"]}},
            artifacts={"items": [{"value": 1}]},
            metadata={"flags": {"enabled": True}},
        )

        snapshot = self.builder.build(context)

        context.inputs["options"]["tags"].append("second")
        context.artifacts["items"][0]["value"] = 2
        context.metadata["flags"]["enabled"] = False

        self.assertEqual(
            snapshot["inputs"]["options"]["tags"],
            ["first"],
        )
        self.assertEqual(
            snapshot["artifacts"]["items"][0]["value"],
            1,
        )
        self.assertIs(snapshot["metadata"]["flags"]["enabled"], True)

    def test_snapshot_mutations_do_not_change_original_context(self):
        context = WorkflowContext(
            inputs={"nested": {"value": 1}},
            artifacts={"items": [1]},
            metadata={"source": "test"},
        )

        snapshot = self.builder.build(context)
        snapshot["inputs"]["nested"]["value"] = 2
        snapshot["artifacts"]["items"].append(3)
        snapshot["metadata"]["source"] = "changed"

        self.assertEqual(context.inputs["nested"]["value"], 1)
        self.assertEqual(context.artifacts["items"], [1])
        self.assertEqual(context.metadata["source"], "test")

    def test_rejects_unsupported_value_in_each_context_mapping(self):
        for mapping_name in ("inputs", "artifacts", "metadata"):
            with self.subTest(mapping=mapping_name):
                context = WorkflowContext()
                getattr(context, mapping_name)["unsupported"] = object()

                with self.assertRaisesRegex(
                    TypeError,
                    "unsupported JSON value",
                ):
                    self.builder.build(context)

    def test_rejects_non_finite_numbers(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                context = WorkflowContext(inputs={"value": value})

                with self.assertRaisesRegex(
                    ValueError,
                    "non-finite number",
                ):
                    self.builder.build(context)

    def test_rejects_non_string_mapping_keys(self):
        context = WorkflowContext()
        context.inputs[1] = "invalid"

        with self.assertRaisesRegex(ValueError, "non-string"):
            self.builder.build(context)

    def test_rejects_empty_mapping_keys(self):
        context = WorkflowContext()
        context.artifacts[""] = "invalid"

        with self.assertRaisesRegex(ValueError, "empty object key"):
            self.builder.build(context)

    def test_rejects_circular_references(self):
        context = WorkflowContext()
        circular = []
        circular.append(circular)
        context.metadata["circular"] = circular

        with self.assertRaisesRegex(ValueError, "circular reference"):
            self.builder.build(context)

    def test_rejects_invalid_context(self):
        with self.assertRaises(TypeError):
            self.builder.build(object())


    def test_projects_task_plan_explicitly(self):
        plan = TaskPlan(
            task_id="task-1",
            required_capability_ids=("research", "writing"),
            candidates=(
                TaskPlanCandidate(
                    agent_id="agent-1",
                    matched_capability_ids=("research", "writing"),
                ),
            ),
        )
        context = WorkflowContext(artifacts={"task_plan": plan})

        snapshot = self.builder.build(context)

        self.assertEqual(
            snapshot["artifacts"]["task_plan"],
            {
                "task_id": "task-1",
                "required_capability_ids": ["research", "writing"],
                "candidates": [
                    {
                        "agent_id": "agent-1",
                        "matched_capability_ids": ["research", "writing"],
                    }
                ],
                "is_feasible": True,
            },
        )
        self.assertIsInstance(
            context.artifacts["task_plan"], TaskPlan
        )
        self.assertEqual(context.artifacts["task_plan"], plan)

    def test_rejects_task_plan_candidate_subclasses(self):
        class ExtendedTaskPlanCandidate(TaskPlanCandidate):
            pass

        candidate = ExtendedTaskPlanCandidate(
            agent_id="agent-1",
            matched_capability_ids=("research",),
        )
        plan = TaskPlan(
            task_id="task-1",
            required_capability_ids=("research",),
            candidates=(candidate,),
        )
        context = WorkflowContext(artifacts={"task_plan": plan})

        with self.assertRaisesRegex(
            TypeError,
            "unsupported TaskPlanCandidate subtype",
        ):
            self.builder.build(context)

    def test_projects_task_execution_result_explicitly(self):
        result = TaskExecutionResult(
            task_id="task-1",
            agent_id="agent-1",
            status=TaskExecutionStatus.COMPLETED,
            result="Task completed",
        )
        context = WorkflowContext(
            artifacts={"task_execution_result": result}
        )

        snapshot = self.builder.build(context)

        self.assertEqual(
            snapshot["artifacts"]["task_execution_result"],
            {
                "task_id": "task-1",
                "agent_id": "agent-1",
                "status": "completed",
                "result": "Task completed",
                "error": None,
            },
        )
        self.assertIsInstance(
            context.artifacts["task_execution_result"],
            TaskExecutionResult,
        )
        self.assertEqual(
            context.artifacts["task_execution_result"], result
        )

    def test_projects_content_workflow_result_explicitly(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
            output_path="outputs/content.md",
            quality_issues=("Missing source", "Weak conclusion"),
        )
        context = WorkflowContext(
            artifacts={"content_workflow_result": result}
        )

        snapshot = self.builder.build(context)

        self.assertEqual(
            snapshot["artifacts"]["content_workflow_result"],
            {
                "status": "NEEDS HUMAN REVIEW",
                "output_path": "outputs/content.md",
                "quality_issues": ["Missing source", "Weak conclusion"],
            },
        )
        self.assertIsInstance(
            context.artifacts["content_workflow_result"],
            ContentWorkflowResult,
        )
        self.assertEqual(
            context.artifacts["content_workflow_result"], result
        )

    def test_projects_domain_objects_inside_nested_json_containers(self):
        plan = TaskPlan(
            task_id="task-2",
            required_capability_ids=("writing",),
            candidates=(),
        )
        context = WorkflowContext(
            artifacts={"nested": [{"plan": plan}]}
        )

        snapshot = self.builder.build(context)

        self.assertEqual(
            snapshot["artifacts"]["nested"][0]["plan"]["task_id"],
            "task-2",
        )

    def test_rejects_unapproved_domain_objects(self):
        @dataclass(frozen=True)
        class UnapprovedArtifact:
            value: str

        context = WorkflowContext(
            artifacts={"unsupported": UnapprovedArtifact("value")}
        )

        with self.assertRaisesRegex(
            TypeError, "unsupported JSON value"
        ):
            self.builder.build(context)

    def test_rejects_unsupported_value_alongside_approved_projection(self):
        plan = TaskPlan(
            task_id="task-3",
            required_capability_ids=("research",),
            candidates=(),
        )
        context = WorkflowContext(
            artifacts={
                "task_plan": plan,
                "unsupported": object(),
            }
        )

        with self.assertRaisesRegex(
            TypeError, "unsupported JSON value"
        ):
            self.builder.build(context)


if __name__ == "__main__":
    unittest.main()
