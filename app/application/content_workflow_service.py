"""Provide the application boundary for content workflow execution."""

from app.workflows.content_workflow_result import ContentWorkflowResult


class ContentWorkflowService:
    """Coordinate content workflow execution through an injected pipeline."""

    def __init__(self, run_content_workflow):
        """Initialize the service with its content workflow pipeline."""
        if not callable(run_content_workflow):
            raise TypeError(
                "Content workflow pipeline must be callable."
            )

        self._run_content_workflow = run_content_workflow

    def execute(
        self,
        topic: str,
        niche: str = "tech",
    ) -> ContentWorkflowResult:
        """Execute the content workflow and return its business result."""
        if not isinstance(topic, str):
            raise TypeError("Topic must be a string.")

        if len(topic.strip()) < 5:
            raise ValueError(
                "Topic must contain at least five non-whitespace characters."
            )

        if not isinstance(niche, str) or not niche.strip():
            raise ValueError("Niche must be a non-empty string.")

        result = self._run_content_workflow(topic, niche)

        if not isinstance(result, ContentWorkflowResult):
            raise TypeError(
                "Content workflow pipeline must return ContentWorkflowResult."
            )

        return result
