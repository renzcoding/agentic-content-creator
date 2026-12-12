"""Adapt content workflow execution to the workflow stage contract."""

from app.application.content_workflow_service import ContentWorkflowService
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_stage_outcome import WorkflowStageOutcome
from app.workflows.workflow_stage_status import WorkflowStageStatus


class ContentWorkflowStageHandler(WorkflowStageHandler):
    """Execute the procedural content workflow as a workflow stage."""

    def __init__(
        self,
        content_workflow_service: ContentWorkflowService,
    ) -> None:
        """Initialize the handler with its application service."""
        if not isinstance(
            content_workflow_service,
            ContentWorkflowService,
        ):
            raise TypeError(
                "Content workflow service must be a ContentWorkflowService."
            )

        self._content_workflow_service = content_workflow_service

    @property
    def stage_name(self) -> str:
        """Return the stable content workflow stage identifier."""
        return "content_workflow"

    def execute(
        self,
        context: WorkflowContext,
    ) -> WorkflowStageOutcome:
        """Execute content generation using the shared workflow context."""
        if not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        if "topic" not in context.inputs:
            raise KeyError("Workflow context input 'topic' is required.")

        topic = context.inputs["topic"]
        niche = context.inputs.get("niche", "tech")

        result = self._content_workflow_service.execute(
            topic=topic,
            niche=niche,
        )

        context.artifacts["content_workflow_result"] = result

        return WorkflowStageOutcome(
            status=WorkflowStageStatus.COMPLETED,
            output=result,
        )
