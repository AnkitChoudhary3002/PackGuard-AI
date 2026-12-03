from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    ProductSpecification,
    RegulatoryRule,
)
from packguard.rules import LocalVectorIndex, retrieve_rules, route_rule_sources
from packguard.validation import (
    DecisionRecord,
    decide_compliance,
    evaluate_rules,
    validate_product_specification,
)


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
    rule_findings: list[ComplianceFinding] = []
    selected_sources: list[str] = []
    decision: DecisionRecord | None = None


def run_compliance_workflow(
    *,
    artwork: ArtworkData,
    product: ProductSpecification,
    rules: Sequence[RegulatoryRule],
    jurisdiction: str,
    rule_query: str | None = None,
    rule_limit: int | None = None,
    vector_index_path: str | None = None,
) -> ComplianceWorkflowResult:
    """Run deterministic product checks and retrieve source-backed rule candidates.

    Artwork extraction is intentionally an input to this function. The
    workflow neither performs OCR nor infers rule applicability. When artwork
    has no extractable text, the validator produces ``REVIEW`` findings.
    """
    if not jurisdiction.strip():
        raise ValueError("jurisdiction must be a non-empty string.")

    findings = validate_product_specification(artwork, product)
    routed_rules = route_rule_sources(rules, jurisdiction)
    query = rule_query or f"{artwork.extracted_text} {product.category}"
    # The persistent local index is intentionally rebuilt from the supplied,
    # source-traceable rule set so stale vectors cannot silently be evaluated.
    index = LocalVectorIndex(vector_index_path)
    index.build(routed_rules)
    semantic_matches = index.search(query, rule_limit)
    candidate_rules = [rule for rule, score in semantic_matches if score > 0]
    if not candidate_rules:
        # Preserve source routing visibility even when the artwork/query shares
        # no vocabulary with a rule.
        candidate_rules = retrieve_rules(routed_rules, limit=rule_limit)
    rule_findings = evaluate_rules(artwork, candidate_rules)
    decision = decide_compliance([*findings, *rule_findings])
    return ComplianceWorkflowResult(
        artwork=artwork,
        findings=findings,
        candidate_rules=candidate_rules,
        rule_findings=rule_findings,
        selected_sources=sorted({rule.source_document for rule in routed_rules}),
        decision=decision,
    )
