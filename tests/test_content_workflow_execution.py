"""Test the content workflow execution boundary."""

import unittest
from unittest.mock import patch

from app.workflows.content_workflow import execute_content_workflow
from app.workflows.content_workflow_result import (
    ContentWorkflowResult,
    ContentWorkflowStatus,
)


class TestContentWorkflowExecution(unittest.TestCase):
    """Test content workflow business execution results."""

    @patch("app.workflows.content_workflow.save_content")
    @patch("app.workflows.content_workflow.quality_check")
    @patch("app.workflows.content_workflow.generate_script")
    @patch("app.workflows.content_workflow.plan_content")
    def test_returns_approved_result(
        self,
        mock_plan,
        mock_generate,
        mock_quality,
        mock_save,
    ):
        mock_plan.return_value = {
            "topic": "AI for business",
            "niche": "tech",
            "target_audience": "Business owners",
            "key_points": ["Automation"],
            "hook_direction": "Ask a question",
            "cta": "Try this today",
        }
        mock_generate.return_value = "HOOK: Use AI to save time."
        mock_quality.return_value = {
            "approved": True,
            "issues": [],
        }
        mock_save.return_value = "outputs/approved.json"

        with patch("builtins.print"):
            result = execute_content_workflow(
                "AI for business",
                "tech",
            )

        self.assertEqual(
            result.status,
            ContentWorkflowStatus.APPROVED,
        )
        self.assertEqual(
            result.output_path,
            "outputs/approved.json",
        )
        self.assertEqual(result.quality_issues, ())

    @patch("app.workflows.content_workflow.MAX_REVISION_ATTEMPTS", 1)
    @patch("app.workflows.content_workflow.save_content")
    @patch("app.workflows.content_workflow.quality_check")
    @patch("app.workflows.content_workflow.generate_script")
    @patch("app.workflows.content_workflow.plan_content")
    def test_returns_human_review_result(
        self,
        mock_plan,
        mock_generate,
        mock_quality,
        mock_save,
    ):
        mock_plan.return_value = {
            "topic": "AI for business",
            "niche": "tech",
            "target_audience": "Business owners",
            "key_points": ["Automation"],
            "hook_direction": "Ask a question",
            "cta": "Try this today",
        }
        mock_generate.return_value = "Draft script for review."
        mock_quality.side_effect = [
            {
                "approved": False,
                "issues": ["Weak hook"],
            },
            {
                "approved": False,
                "issues": ["Weak hook"],
            },
        ]
        mock_save.return_value = "outputs/review.json"

        with patch("builtins.print"):
            result = execute_content_workflow(
                "AI for business",
                "tech",
            )

        self.assertEqual(
            result.status,
            ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
        )
        self.assertEqual(
            result.output_path,
            "outputs/review.json",
        )
        self.assertEqual(
            result.quality_issues,
            ("Weak hook",),
        )


if __name__ == "__main__":
    unittest.main()
