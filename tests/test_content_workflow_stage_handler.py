"""Test content workflow stage execution."""

import unittest
from unittest.mock import patch

from app.application.content_workflow_service import ContentWorkflowService
from app.workflows.content_workflow_result import (
    ContentWorkflowResult,
    ContentWorkflowStatus,
)
from app.workflows.content_workflow_stage_handler import (
    ContentWorkflowStageHandler,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_stage_status import WorkflowStageStatus


class TestContentWorkflowStageHandler(unittest.TestCase):
    def setUp(self):
        self.pipeline = lambda topic, niche: None
        self.service = ContentWorkflowService(self.pipeline)
        self.handler = ContentWorkflowStageHandler(self.service)
        self.context = WorkflowContext(
            inputs={
                "topic": "AI for business",
                "niche": "tech",
            }
        )

    def test_rejects_invalid_content_workflow_service(self):
        with self.assertRaises(TypeError):
            ContentWorkflowStageHandler(object())

    def test_exposes_stage_name(self):
        self.assertEqual(self.handler.stage_name, "content_workflow")

    def test_rejects_invalid_context(self):
        with self.assertRaises(TypeError):
            self.handler.execute(object())

    def test_requires_topic_input(self):
        context = WorkflowContext(inputs={"niche": "tech"})

        with self.assertRaisesRegex(KeyError, "topic"):
            self.handler.execute(context)

    def test_maps_approved_result_to_completed_outcome(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.APPROVED,
            output_path="outputs/approved.json",
        )

        with patch.object(
            self.service,
            "execute",
            return_value=result,
        ) as execute:
            outcome = self.handler.execute(self.context)

        self.assertEqual(
            outcome.status,
            WorkflowStageStatus.COMPLETED,
        )
        self.assertIs(outcome.output, result)
        self.assertIs(
            self.context.artifacts["content_workflow_result"],
            result,
        )
        execute.assert_called_once_with(
            topic="AI for business",
            niche="tech",
        )

    def test_maps_human_review_result_to_completed_outcome(self):
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
            output_path="outputs/review.json",
            quality_issues=("Weak hook",),
        )

        with patch.object(
            self.service,
            "execute",
            return_value=result,
        ):
            outcome = self.handler.execute(self.context)

        self.assertEqual(
            outcome.status,
            WorkflowStageStatus.COMPLETED,
        )
        self.assertIs(outcome.output, result)
        self.assertEqual(
            outcome.output.status,
            ContentWorkflowStatus.NEEDS_HUMAN_REVIEW,
        )

    def test_uses_default_niche_when_not_provided(self):
        context = WorkflowContext(
            inputs={"topic": "AI for business"}
        )
        result = ContentWorkflowResult(
            status=ContentWorkflowStatus.APPROVED,
            output_path="outputs/approved.json",
        )

        with patch.object(
            self.service,
            "execute",
            return_value=result,
        ) as execute:
            self.handler.execute(context)

        execute.assert_called_once_with(
            topic="AI for business",
            niche="tech",
        )

    def test_propagates_service_exception(self):
        with patch.object(
            self.service,
            "execute",
            side_effect=RuntimeError("Pipeline failed"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Pipeline failed"):
                self.handler.execute(self.context)


if __name__ == "__main__":
    unittest.main()
