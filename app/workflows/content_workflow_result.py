"""Provide immutable business results for content workflow execution."""

from dataclasses import dataclass
from enum import Enum


class ContentWorkflowStatus(Enum):
    """Represent the business decision produced by content quality review."""

    APPROVED = "APPROVED"
    NEEDS_HUMAN_REVIEW = "NEEDS HUMAN REVIEW"


@dataclass(frozen=True)
class ContentWorkflowResult:
    """Represent a completed content workflow business result."""

    status: ContentWorkflowStatus
    output_path: str
    quality_issues: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate content workflow result data."""
        if not isinstance(self.status, ContentWorkflowStatus):
            raise TypeError(
                "Status must be a ContentWorkflowStatus."
            )

        if not isinstance(self.output_path, str):
            raise TypeError("Output path must be a string.")

        normalized_path = self.output_path.strip()
        if not normalized_path:
            raise ValueError("Output path must not be empty.")

        object.__setattr__(self, "output_path", normalized_path)

        if not isinstance(self.quality_issues, tuple):
            raise TypeError("Quality issues must be a tuple.")

        normalized_issues = []

        for issue in self.quality_issues:
            if not isinstance(issue, str):
                raise TypeError("Every quality issue must be a string.")

            normalized_issue = issue.strip()
            if not normalized_issue:
                raise ValueError("Quality issues must not be empty.")

            normalized_issues.append(normalized_issue)

        object.__setattr__(
            self,
            "quality_issues",
            tuple(normalized_issues),
        )
