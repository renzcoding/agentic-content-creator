import unittest

from app.workflows.content_workflow_result import (
    ContentWorkflowResult,
    ContentWorkflowStatus,
)


class TestContentWorkflowResult(unittest.TestCase):
    def test_creates_approved_result(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.APPROVED,
            output_path="outputs/content.json",
        )

        self.assertEqual(
            result.status,
            ContentWorkflowStatus.APPROVED,
        )
        self.assertEqual(result.output_path, "outputs/content.json")
        self.assertEqual(result.quality_issues, ())

    def test_creates_human_review_result(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
            output_path="outputs/content.json",
            quality_issues=("Weak hook",),
        )

        self.assertEqual(
            result.status,
            ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
        )
        self.assertEqual(result.quality_issues, ("Weak hook",))

    def test_rejects_invalid_status(self):
        with self.assertRaises(TypeError):
            ContentWorkflowResult(
                status="APPROVED",
                output_path="outputs/content.json",
            )

    def test_rejects_empty_output_path(self):
        with self.assertRaises(ValueError):
            ContentWorkflowResult(
                status=ContentWorkflowStatus.APPROVED,
                output_path=" ",
            )

    def test_rejects_invalid_quality_issues_type(self):
        with self.assertRaises(TypeError):
            ContentWorkflowResult(
                status=ContentWorkflowStatus.APPROVED,
                output_path="outputs/content.json",
                quality_issues=["Weak hook"],
            )

    def test_rejects_empty_quality_issue(self):
        with self.assertRaises(ValueError):
            ContentWorkflowResult(
                status=ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
                output_path="outputs/content.json",
                quality_issues=(" ",),
            )

    def test_result_is_immutable(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.APPROVED,
            output_path="outputs/content.json",
        )

        with self.assertRaises(AttributeError):
            result.output_path = "outputs/other.json"

if __name__ == "__main__":
    unittest.main()
