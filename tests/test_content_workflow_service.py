"""Test application-level content workflow execution."""

import unittest
from unittest.mock import Mock

from app.application.content_workflow_service import ContentWorkflowService
from app.workflows.content_workflow_result import (
    ContentWorkflowResult,
    ContentWorkflowStatus,
)


class TestContentWorkflowService(unittest.TestCase):
    """Test content workflow application service contracts."""

    def setUp(self):
        self.pipeline = Mock()
        self.pipeline.return_value = ContentWorkflowResult(
            status=ContentWorkflowStatus.APPROVED,
            output_path="outputs/content.json",
        )
        self.service = ContentWorkflowService(
            run_content_workflow=self.pipeline,
        )

    def test_accepts_pipeline_dependency(self):
        self.assertIs(
            self.service._run_content_workflow,
            self.pipeline,
        )

    def test_rejects_missing_pipeline_dependency(self):
        with self.assertRaises(TypeError):
            ContentWorkflowService()

    def test_rejects_invalid_pipeline_dependency(self):
        with self.assertRaises(TypeError):
            ContentWorkflowService(
                run_content_workflow=None,
            )

    def test_executes_pipeline_and_returns_result(self):
        result = self.service.execute(
            topic="AI for small businesses",
            niche="tech",
        )

        self.pipeline.assert_called_once_with(
            "AI for small businesses",
            "tech",
        )
        self.assertIsInstance(result, ContentWorkflowResult)

    def test_rejects_short_topic_without_executing_pipeline(self):
        with self.assertRaises(ValueError):
            self.service.execute(
                topic="AI",
                niche="tech",
            )

        self.pipeline.assert_not_called()

    def test_preserves_human_review_business_result(self):
        expected = ContentWorkflowResult(
            status=ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
            output_path="outputs/review.json",
            quality_issues=("Hook needs improvement.",),
        )
        self.pipeline.return_value = expected

        result = self.service.execute(
            topic="AI for small businesses",
        )

        self.assertIs(result, expected)

    def test_propagates_pipeline_exception(self):
        self.pipeline.side_effect = RuntimeError("Pipeline failed.")

        with self.assertRaisesRegex(RuntimeError, "Pipeline failed."):
            self.service.execute(
                topic="AI for small businesses",
            )

    def test_rejects_invalid_pipeline_result(self):
        self.pipeline.return_value = None

        with self.assertRaises(TypeError):
            self.service.execute(
                topic="AI for small businesses",
            )


if __name__ == "__main__":
    unittest.main()
