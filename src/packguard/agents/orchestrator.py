from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    ProductSpecification,
    RegulatoryRule,
)
from packguard.rules import retrieve_rules
from packguard.validation import validate_product_specification


class ComplianceWorkflowResult(BaseModel):
    """Output of deterministic compliance workflow steps.

    ``candidate_rules`` are retrieved source material, not a legal
    applicability decision and not an assertion that a finding violates a
    particular rule.
    """

    model_config = ConfigDict(extra="forbid")

    artwork: ArtworkData
    findings: list[ComplianceFinding]
    candidate_rules: list[RegulatoryRule]


def run_compliance_workflow(
    *,
    artwork: ArtworkData,
    product: ProductSpecification,
    rules: Sequence[RegulatoryRule],
    jurisdiction: str,
    rule_query: str | None = None,
    rule_limit: int | None = None,
) -> ComplianceWorkflowResult:
    """Run deterministic product checks and retrieve source-backed rule candidates.

    Artwork extraction is intentionally an input to this function. The
    workflow neither performs OCR nor infers rule applicability. When artwork
    has no extractable text, the validator produces ``REVIEW`` findings.
    """
    if not jurisdiction.strip():
        raise ValueError("jurisdiction must be a non-empty string.")

    findings = validate_product_specification(artwork, product)
    candidate_rules = retrieve_rules(
        rules,
        query=rule_query,
        jurisdiction=jurisdiction,
        limit=rule_limit,
    )
    return ComplianceWorkflowResult(
        artwork=artwork,
        findings=findings,
        candidate_rules=candidate_rules,
    )
