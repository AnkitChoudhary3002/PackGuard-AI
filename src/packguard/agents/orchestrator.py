from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    FindingStatus,
    ProductSpecification,
    RegulatoryRule,
)
from packguard.openrouter import OpenRouterClient, OpenRouterError
from packguard.rules import LocalVectorIndex, retrieve_rules, route_rule_sources
from packguard.validation import (
    DecisionRecord,
    decide_compliance,
    evaluate_rules,
    validate_product_specification,
)
from packguard.validation.semantic import (
    evaluate_rules_with_openrouter,
    review_rules,
)


def _vision_context(analysis: dict[str, Any] | None) -> tuple[str, bool]:
    if analysis is None:
        return "", False
    vision = analysis.get("vision")
    if not isinstance(vision, dict):
        return "", False
    evidence = cast(dict[str, Any], vision).get("evidence")
    if not isinstance(evidence, dict):
        return "", False
    evidence_data = cast(dict[str, Any], evidence)

    parts = [str(evidence_data.get("extracted_text", ""))]
    for key in ("symbols", "colours", "layout_observations"):
        observations = evidence_data.get(key)
        if isinstance(observations, list):
            for item in cast(list[Any], observations):
                if isinstance(item, dict):
                    label = cast(dict[str, Any], item).get("label")
                    if isinstance(label, str):
                        parts.append(label)
    return " ".join(parts), evidence_data.get("requires_human_review") is True


def _empty_findings() -> list[ComplianceFinding]:
    return []


class ComplianceWorkflowResult(BaseModel):
    """Evidence-backed output of a completed compliance workflow.

    ``candidate_rules`` are retrieved source material, not a legal
    applicability decision and not an assertion that a finding violates a
    particular rule.
    """

    model_config = ConfigDict(extra="forbid")

    artwork: ArtworkData
    findings: list[ComplianceFinding]
    candidate_rules: list[RegulatoryRule]
    rule_findings: list[ComplianceFinding] = Field(default_factory=_empty_findings)
    selected_sources: list[str] = Field(default_factory=list)
    decision: DecisionRecord | None = None
    retrieval_method: str = "local-hashed-vector"
    workflow_warnings: list[str] = Field(default_factory=list)


def run_compliance_workflow(
    *,
    artwork: ArtworkData,
    product: ProductSpecification,
    rules: Sequence[RegulatoryRule],
    jurisdiction: str,
    rule_query: str | None = None,
    rule_limit: int | None = 8,
    vector_index_path: str | None = None,
    artwork_analysis: dict[str, Any] | None = None,
    openrouter_client: OpenRouterClient | None = None,
) -> ComplianceWorkflowResult:
    """Check product data and retrieve/evaluate cited source-backed rules.

    OCR remains an input to this function. The workflow does not infer legal
    applicability, and model findings require verified artwork/rule quotations.
    """
    if not jurisdiction.strip():
        raise ValueError("jurisdiction must be a non-empty string.")

    findings = validate_product_specification(artwork, product)
    routed_rules = route_rule_sources(rules, jurisdiction)
    workflow_warnings: list[str] = []
    vision_review_reasons: list[str] = []
    if artwork_analysis is not None:
        if error := artwork_analysis.get("vision_error"):
            workflow_warnings.append(f"Artwork vision unavailable: {error}")
            vision_review_reasons.append(str(error))
        if warning := artwork_analysis.get("vision_warning"):
            workflow_warnings.append(str(warning))
    analysis_text, vision_needs_review = _vision_context(artwork_analysis)
    if vision_needs_review:
        vision_review_reasons.append(
            "OpenRouter flagged the visual evidence for human review."
        )
    if vision_review_reasons:
        findings.append(
            ComplianceFinding(
                check_id="ARTWORK-VISION",
                status=FindingStatus.REVIEW,
                explanation=" ".join(vision_review_reasons),
                evidence=[
                    f"Artwork reviewed: {artwork.filename}.",
                    "OCR text remains the citation source; visual findings "
                    "require human confirmation.",
                ],
            )
        )
    query = rule_query or f"{artwork.extracted_text} {analysis_text} {product.category}"
    embedding_model = (
        openrouter_client.embedding_model
        if openrouter_client is not None
        else "local-hashed-token-v1"
    )
    embedder = openrouter_client.embed_texts if openrouter_client is not None else None
    try:
        index = LocalVectorIndex(
            vector_index_path,
            embedding_model=embedding_model,
            embedder=embedder,
        )
    except ValueError as exc:
        if "embedding model does not match" not in str(exc):
            raise
        workflow_warnings.append(
            "The saved index uses another embedding model; using an in-memory "
            "index for this review."
        )
        index = LocalVectorIndex(
            embedding_model=embedding_model,
            embedder=embedder,
        )

    if not rules and index.records:
        indexed_rules = [
            RegulatoryRule.model_validate(record["rule"]) for record in index.records
        ]
        routed_rules = route_rule_sources(indexed_rules, jurisdiction)
        routed_ids = {rule.rule_id for rule in routed_rules}
        index.records = [
            record
            for record in index.records
            if RegulatoryRule.model_validate(record["rule"]).rule_id in routed_ids
        ]

    retrieval_method = (
        "openrouter-embeddings"
        if openrouter_client is not None
        else "local-hashed-vector"
    )
    embedding_failed = False
    try:
        if rules and routed_rules:
            rules_fingerprint = hashlib.sha256(
                json.dumps(
                    [rule.model_dump(mode="json") for rule in routed_rules],
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()
            needs_build = (
                not index.records
                or index.metadata.get("rules_fingerprint") != rules_fingerprint
            )
            if needs_build:
                index.build(
                    routed_rules,
                    metadata={"rules_fingerprint": rules_fingerprint},
                )
        semantic_matches = index.search(query, rule_limit) if routed_rules else []
    except OpenRouterError as exc:
        embedding_failed = True
        retrieval_method = "keyword-fallback"
        workflow_warnings.append(
            "OpenRouter embeddings unavailable; keyword retrieval was used "
            f"and cannot establish compliance: {exc}"
        )
        semantic_matches = []

    candidate_rules = [rule for rule, _ in semantic_matches]
    if embedding_failed:
        candidate_rules = retrieve_rules(
            routed_rules,
            query=query,
            limit=rule_limit,
        )
    if not candidate_rules and routed_rules:
        # Preserve source routing visibility even when the artwork/query shares
        # no vocabulary with a rule.
        candidate_rules = retrieve_rules(routed_rules, limit=rule_limit)

    if openrouter_client is None:
        rule_findings = evaluate_rules(artwork, candidate_rules)
    else:
        review_only_rules: list[RegulatoryRule] = []
        structured_rules: list[RegulatoryRule] = []
        semantic_rules: list[RegulatoryRule] = []
        for rule in candidate_rules:
            if rule.rule_type == "review_only":
                review_only_rules.append(rule)
            elif (rule.condition or {}).get("required") is True and isinstance(
                (rule.condition or {}).get("field"), str
            ):
                structured_rules.append(rule)
            else:
                semantic_rules.append(rule)
        structured_findings = evaluate_rules(artwork, structured_rules)
        review_only_findings = review_rules(
            artwork,
            review_only_rules,
            "This company rule source is not marked approved; human review is "
            "required before using it as a compliance criterion.",
        )
        if embedding_failed:
            semantic_findings = review_rules(
                artwork,
                semantic_rules,
                "OpenRouter embeddings were unavailable; this rule was not "
                "evaluated. Review the cited source and OCR text manually.",
            )
        else:
            try:
                semantic_findings = evaluate_rules_with_openrouter(
                    artwork,
                    semantic_rules,
                    openrouter_client,
                )
            except OpenRouterError as exc:
                workflow_warnings.append(
                    f"OpenRouter compliance reasoning unavailable: {exc}"
                )
                semantic_findings = review_rules(
                    artwork,
                    semantic_rules,
                    "OpenRouter could not produce verifiable cited findings; "
                    "human review is required.",
                )
        findings_by_id = {
            finding.rule_id: finding
            for finding in (
                *structured_findings,
                *review_only_findings,
                *semantic_findings,
            )
        }
        rule_findings = [findings_by_id[rule.rule_id] for rule in candidate_rules]

    if not candidate_rules and not routed_rules:
        rule_findings.append(
            ComplianceFinding(
                check_id="RULE-SOURCES",
                status=FindingStatus.REVIEW,
                explanation=(
                    "No applicable rule sources were available for this jurisdiction."
                ),
                evidence=[f"Jurisdiction reviewed: {jurisdiction}"],
            )
        )
    decision = decide_compliance([*findings, *rule_findings])
    return ComplianceWorkflowResult(
        artwork=artwork,
        findings=findings,
        candidate_rules=candidate_rules,
        rule_findings=rule_findings,
        selected_sources=sorted({rule.source_document for rule in routed_rules}),
        decision=decision,
        retrieval_method=retrieval_method,
        workflow_warnings=workflow_warnings,
    )
