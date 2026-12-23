from __future__ import annotations

from typing import Any

from packguard.agents.orchestrator import ComplianceWorkflowResult
from packguard.models import ArtworkData, ComplianceFinding, RegulatoryRule
from packguard.validation import DecisionRecord

ARTWORK_ANALYSIS_SCHEMA_VERSION = "1.0"


def build_artwork_analysis(artwork: ArtworkData) -> dict[str, Any]:
    """Build portable OCR evidence to anchor vision and RAG analysis.

    The UI can add OpenRouter observations, but this extracted text remains the
    source used to validate artwork citations.
    """
    return {
        "schema_version": ARTWORK_ANALYSIS_SCHEMA_VERSION,
        "filename": artwork.filename,
        "page_count": artwork.page_count,
        "extracted_text": artwork.extracted_text,
        "pages": [
            {
                "page_number": page.page_number,
                "text_blocks": [
                    block.model_dump(mode="json") for block in page.text_blocks
                ],
            }
            for page in artwork.pages
        ],
        "analysis_source": "current-text-extraction",
    }


class ComplianceReport(ComplianceWorkflowResult):
    """Structured, serializable report for a completed compliance workflow."""

    def to_json(self) -> str:
        """Return a human-readable JSON representation of the report."""
        return self.model_dump_json(indent=2)


def build_compliance_report(
    workflow_result: ComplianceWorkflowResult,
) -> ComplianceReport:
    """Create a report without changing findings or candidate-rule evidence."""
    return ComplianceReport(
        artwork=ArtworkData.model_validate(workflow_result.artwork),
        findings=[
            ComplianceFinding.model_validate(finding)
            for finding in workflow_result.findings
        ],
        candidate_rules=[
            RegulatoryRule.model_validate(rule)
            for rule in workflow_result.candidate_rules
        ],
        rule_findings=[
            ComplianceFinding.model_validate(finding)
            for finding in workflow_result.rule_findings
        ],
        selected_sources=list(workflow_result.selected_sources),
        decision=(
            DecisionRecord.model_validate(workflow_result.decision)
            if workflow_result.decision is not None
            else None
        ),
        retrieval_method=workflow_result.retrieval_method,
        workflow_warnings=list(workflow_result.workflow_warnings),
    )
