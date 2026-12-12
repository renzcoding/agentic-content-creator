import unittest
from dataclasses import FrozenInstanceError
from uuid import UUID

from app.workflows import (
    WorkflowResult,
    WorkflowStageResult,
    WorkflowStageStatus,
    WorkflowStatus,
)


class TestWorkflowStageResult(unittest.TestCase):
    def test_accepts_structured_output(self):
        output = {"scenes": [{"description": "Opening scene"}]}

        result = WorkflowStageResult(
            stage_name="visual_planning",
            status=WorkflowStageStatus.COMPLETED,
            output=output,
        )

        self.assertEqual(result.output, output)

    def test_normalizes_stage_name(self):
        result = WorkflowStageResult(
            stage_name="  planning  ",
            status=WorkflowStageStatus.PENDING,
        )
        self.assertEqual(result.stage_name, "planning")

    def test_normalizes_error(self):
        result = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.FAILED,
            error="  Planning failed  ",
        )
        self.assertEqual(result.error, "Planning failed")

    def test_rejects_empty_stage_name(self):
        with self.assertRaises(ValueError):
            WorkflowStageResult(
                stage_name=" ",
                status=WorkflowStageStatus.PENDING,
            )

    def test_rejects_invalid_status(self):
        with self.assertRaises(TypeError):
            WorkflowStageResult(
                stage_name="planning",
                status="completed",
            )

    def test_failed_stage_requires_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageResult(
                stage_name="script_generation",
                status=WorkflowStageStatus.FAILED,
            )

    def test_non_failed_stage_rejects_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageResult(
                stage_name="planning",
                status=WorkflowStageStatus.COMPLETED,
                error="Unexpected error",
            )

    def test_rejects_empty_error(self):
        with self.assertRaises(ValueError):
            WorkflowStageResult(
                stage_name="planning",
                status=WorkflowStageStatus.FAILED,
                error=" ",
            )

    def test_result_is_immutable(self):
        result = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.PENDING,
        )

        with self.assertRaises(FrozenInstanceError):
            result.stage_name = "changed"


class TestWorkflowResult(unittest.TestCase):
    def test_generates_uuid_v4(self):
        result = WorkflowResult(status=WorkflowStatus.PENDING)

        self.assertEqual(UUID(result.workflow_id).version, 4)

    def test_accepts_stage_results(self):
        stage = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.COMPLETED,
            output={"topic": "AI"},
        )

        result = WorkflowResult(
            status=WorkflowStatus.COMPLETED,
            stage_results=(stage,),
        )

        self.assertEqual(result.stage_results, (stage,))

    def test_rejects_invalid_workflow_id(self):
        with self.assertRaises(ValueError):
            WorkflowResult(
                status=WorkflowStatus.PENDING,
                workflow_id="invalid",
            )

    def test_rejects_non_uuid_v4_workflow_id(self):
        with self.assertRaises(ValueError):
            WorkflowResult(
                status=WorkflowStatus.PENDING,
                workflow_id="00000000-0000-0000-0000-000000000001",
            )

    def test_rejects_invalid_status(self):
        with self.assertRaises(TypeError):
            WorkflowResult(status="completed")

    def test_rejects_non_tuple_stage_results(self):
        with self.assertRaises(TypeError):
            WorkflowResult(
                status=WorkflowStatus.PENDING,
                stage_results=[],
            )

    def test_rejects_invalid_stage_result_item(self):
        with self.assertRaises(TypeError):
            WorkflowResult(
                status=WorkflowStatus.PENDING,
                stage_results=("invalid",),
            )

    def test_normalizes_error(self):
        result = WorkflowResult(
            status=WorkflowStatus.FAILED,
            error="  Workflow failed  ",
        )
        self.assertEqual(result.error, "Workflow failed")

    def test_failed_workflow_requires_error(self):
        with self.assertRaises(ValueError):
            WorkflowResult(status=WorkflowStatus.FAILED)

    def test_non_failed_workflow_rejects_error(self):
        with self.assertRaises(ValueError):
            WorkflowResult(
                status=WorkflowStatus.COMPLETED,
                error="Unexpected error",
            )

    def test_completed_workflow_rejects_failed_stage(self):
        failed_stage = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.FAILED,
            error="Stage failed",
        )

        with self.assertRaises(ValueError):
            WorkflowResult(
                status=WorkflowStatus.COMPLETED,
                stage_results=(failed_stage,),
            )

    def test_completed_workflow_rejects_non_terminal_stages(self):
        for stage_status in (
            WorkflowStageStatus.PENDING,
            WorkflowStageStatus.IN_PROGRESS,
        ):
            with self.subTest(stage_status=stage_status):
                stage = WorkflowStageResult(
                    stage_name="planning",
                    status=stage_status,
                )

                with self.assertRaises(ValueError):
                    WorkflowResult(
                        status=WorkflowStatus.COMPLETED,
                        stage_results=(stage,),
                    )

    def test_failed_stage_requires_failed_workflow(self):
        failed_stage = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.FAILED,
            error="Stage failed",
        )

        with self.assertRaises(ValueError):
            WorkflowResult(
                status=WorkflowStatus.PENDING,
                stage_results=(failed_stage,),
            )

    def test_completed_workflow_accepts_skipped_stage(self):
        skipped_stage = WorkflowStageResult(
            stage_name="optional_review",
            status=WorkflowStageStatus.SKIPPED,
        )

        result = WorkflowResult(
            status=WorkflowStatus.COMPLETED,
            stage_results=(skipped_stage,),
        )

        self.assertEqual(result.stage_results, (skipped_stage,))

    def test_failed_workflow_accepts_completed_stages(self):
        completed_stage = WorkflowStageResult(
            stage_name="planning",
            status=WorkflowStageStatus.COMPLETED,
        )

        result = WorkflowResult(
            status=WorkflowStatus.FAILED,
            stage_results=(completed_stage,),
            error="Workflow-level failure",
        )

        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(result.stage_results, (completed_stage,))

    def test_result_is_immutable(self):
        result = WorkflowResult(status=WorkflowStatus.PENDING)

        with self.assertRaises(FrozenInstanceError):
            result.status = WorkflowStatus.COMPLETED


if __name__ == "__main__":
    unittest.main()
