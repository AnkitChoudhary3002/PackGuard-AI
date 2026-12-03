from __future__ import annotations

from packguard.agents.orchestrator import ComplianceWorkflowResult
from packguard.models import ArtworkData, ComplianceFinding, RegulatoryRule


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
    )
