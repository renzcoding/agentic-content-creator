import unittest
from uuid import UUID

from app.workflows.workflow_context import WorkflowContext


class TestWorkflowContext(unittest.TestCase):
    def test_generates_uuid_v4_by_default(self):
        context = WorkflowContext()

        parsed_id = UUID(context.workflow_id)

        self.assertEqual(parsed_id.version, 4)

    def test_accepts_valid_uuid_v4(self):
        workflow_id = "123e4567-e89b-42d3-a456-426614174000"

        context = WorkflowContext(workflow_id=workflow_id)

        self.assertEqual(context.workflow_id, workflow_id)

    def test_normalizes_uuid(self):
        workflow_id = "123E4567-E89B-42D3-A456-426614174000"

        context = WorkflowContext(workflow_id=workflow_id)

        self.assertEqual(
            context.workflow_id,
            workflow_id.lower(),
        )

    def test_rejects_non_string_workflow_id(self):
        with self.assertRaises(TypeError):
            WorkflowContext(workflow_id=123)

    def test_rejects_invalid_workflow_id(self):
        with self.assertRaises(ValueError):
            WorkflowContext(workflow_id="invalid")

    def test_rejects_non_v4_workflow_id(self):
        with self.assertRaises(ValueError):
            WorkflowContext(
                workflow_id="123e4567-e89b-12d3-a456-426614174000"
            )

    def test_initializes_empty_mappings_by_default(self):
        context = WorkflowContext()

        self.assertEqual(context.inputs, {})
        self.assertEqual(context.artifacts, {})
        self.assertEqual(context.metadata, {})

    def test_accepts_context_mappings(self):
        context = WorkflowContext(
            inputs={"topic": "AI"},
            artifacts={"script": "Generated script"},
            metadata={"attempt": 1},
        )

        self.assertEqual(context.inputs["topic"], "AI")
        self.assertEqual(
            context.artifacts["script"],
            "Generated script",
        )
        self.assertEqual(context.metadata["attempt"], 1)

    def test_rejects_non_dictionary_mappings(self):
        for field_name in ("inputs", "artifacts", "metadata"):
            with self.subTest(field_name=field_name):
                with self.assertRaises(TypeError):
                    WorkflowContext(**{field_name: []})

    def test_rejects_non_string_mapping_keys(self):
        for field_name in ("inputs", "artifacts", "metadata"):
            with self.subTest(field_name=field_name):
                with self.assertRaises(TypeError):
                    WorkflowContext(**{field_name: {1: "value"}})

    def test_rejects_empty_mapping_keys(self):
        for field_name in ("inputs", "artifacts", "metadata"):
            with self.subTest(field_name=field_name):
                with self.assertRaises(ValueError):
                    WorkflowContext(**{field_name: {" ": "value"}})

    def test_defensively_copies_initial_mappings(self):
        original = {"nested": {"value": "before"}}

        context = WorkflowContext(inputs=original)

        original["nested"]["value"] = "after"

        self.assertEqual(
            context.inputs["nested"]["value"],
            "before",
        )

    def test_defensively_copies_nested_values(self):
        original = {"items": ["first"]}

        context = WorkflowContext(artifacts=original)

        original["items"].append("second")

        self.assertEqual(
            context.artifacts["items"],
            ["first"],
        )

    def test_context_mappings_remain_mutable(self):
        context = WorkflowContext()

        context.inputs["topic"] = "AI"
        context.artifacts["script"] = "Generated script"
        context.metadata["attempt"] = 2

        self.assertEqual(context.inputs["topic"], "AI")
        self.assertEqual(
            context.artifacts["script"],
            "Generated script",
        )
        self.assertEqual(context.metadata["attempt"], 2)

    def test_context_instances_have_independent_mappings(self):
        first = WorkflowContext()
        second = WorkflowContext()

        first.artifacts["script"] = "First script"

        self.assertNotIn("script", second.artifacts)


if __name__ == "__main__":
    unittest.main()
