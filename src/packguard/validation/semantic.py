from __future__ import annotations

import json
import unicodedata
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    FindingSeverity,
    FindingStatus,
)
from packguard.openrouter import OpenRouterClient, OpenRouterError
from packguard.rules import RegulatoryRule, embed_text
from packguard.rules.vector_index import cosine_similarity


class ComplianceDecision(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    HUMAN_REVIEW = "HUMAN REVIEW"


class DecisionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ComplianceDecision
    rationale: str
    calibration_state: Literal["CONFIGURED", "CALIBRATED"] = "CONFIGURED"
    uncertainty_low: float = Field(default=0.40, ge=0, le=1)
    uncertainty_high: float = Field(default=0.70, ge=0, le=1)


class _RuleAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rule_id: str = Field(min_length=1)
    status: FindingStatus
    explanation: str = Field(min_length=1)
    artwork_quote: str
    rule_quote: str = Field(min_length=1)


class _RuleAssessmentBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[_RuleAssessment]


def _rule_text(rule: RegulatoryRule) -> str:
    return f"{rule.title} {rule.description}"


def _normalise_citation(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _contains_citation(source: str, quote: str) -> bool:
    return bool(quote) and _normalise_citation(quote) in _normalise_citation(source)


def _rule_citation(rule: RegulatoryRule) -> str:
    page = f", page {rule.source_page}" if rule.source_page is not None else ""
    section = f", section {rule.source_section}" if rule.source_section else ""
    return f"Rule citation: {rule.source_document}{page}{section}."


def review_rules(
    artwork: ArtworkData,
    rules: list[RegulatoryRule],
    reason: str,
) -> list[ComplianceFinding]:
    """Create explicit, source-cited review findings when AI is unavailable."""
    return [
        ComplianceFinding(
            check_id=f"RULE-{rule.rule_id}",
            rule_id=rule.rule_id,
            status=FindingStatus.REVIEW,
            explanation=reason,
            evidence=[
                _rule_citation(rule),
                f"Artwork reviewed: {artwork.filename}; "
                "automated evaluation unavailable.",
            ],
        )
        for rule in rules
    ]


def evaluate_rules_with_openrouter(
    artwork: ArtworkData,
    rules: list[RegulatoryRule],
    client: OpenRouterClient,
) -> list[ComplianceFinding]:
    """Evaluate retrieved rules and accept only verifiable artwork/rule quotes."""
    if not rules:
        return []
    rule_context = [
        {
            "rule_id": rule.rule_id,
            "title": rule.title,
            "description": rule.description,
            "source_document": rule.source_document,
            "source_page": rule.source_page,
            "source_section": rule.source_section,
        }
        for rule in rules
    ]
    response = client.complete_json(
        schema_name="cited_compliance_findings",
        schema_model=_RuleAssessmentBatch,
        messages=[
            {
                "role": "system",
                "content": (
                    "Assess each supplied packaging rule against only the provided "
                    "OCR text. Return exactly one finding for every supplied rule. "
                    "Use PASS or FAIL only when both artwork_quote and rule_quote "
                    "are exact quotations from their respective inputs. If required "
                    "evidence is absent or OCR is insufficient, use REVIEW. Never "
                    "invent citations, rule IDs, page numbers, or legal requirements."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Artwork filename: "
                    + artwork.filename
                    + "\nArtwork OCR text:\n"
                    + artwork.extracted_text
                    + "\nRetrieved rule passages:\n"
                    + json.dumps(rule_context, ensure_ascii=True)
                ),
            },
        ],
    )

    expected = {rule.rule_id for rule in rules}
    actual = [finding.rule_id for finding in response.findings]
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise OpenRouterError(
            "OpenRouter did not return exactly one finding for each retrieved rule."
        )
    assessments = {finding.rule_id: finding for finding in response.findings}
    results: list[ComplianceFinding] = []
    for rule in rules:
        assessment = assessments[rule.rule_id]
        artwork_quote_valid = _contains_citation(
            artwork.extracted_text, assessment.artwork_quote
        )
        rule_quote_valid = _contains_citation(rule.description, assessment.rule_quote)
        valid = artwork_quote_valid and rule_quote_valid
        status = assessment.status if valid else FindingStatus.REVIEW
        explanation = assessment.explanation
        if not valid:
            explanation += " Citation could not be verified; human review is required."

        evidence = [_rule_citation(rule)]
        if rule_quote_valid:
            evidence.append(f"Rule text: {assessment.rule_quote}")
        if artwork_quote_valid:
            page_number, bbox = _artwork_quote_location(
                artwork, assessment.artwork_quote
            )
            page = f", page {page_number}" if page_number is not None else ""
            evidence.append(
                f"Artwork citation: {artwork.filename}{page}; "
                f'quote: "{assessment.artwork_quote}"'
            )
        else:
            page_number, bbox = None, None
            evidence.append(
                f"Artwork reviewed: {artwork.filename}; no verifiable OCR quote."
            )
        results.append(
            ComplianceFinding(
                check_id=f"RULE-{rule.rule_id}",
                rule_id=rule.rule_id,
                status=status,
                explanation=explanation,
                evidence=evidence,
                artwork_page=page_number,
                artwork_bbox=bbox,
            )
        )
    return results


def _artwork_quote_location(
    artwork: ArtworkData, quote: str
) -> tuple[int | None, tuple[float, float, float, float] | None]:
    normalized_quote = _normalise_citation(quote)
    for page in artwork.pages:
        for block in page.text_blocks:
            if normalized_quote in _normalise_citation(block.text):
                return page.page_number, block.bbox
    if artwork.page_count == 1:
        return 1, None
    return None, None


def _artwork_field_evidence(
    artwork: ArtworkData,
    terms: tuple[str, ...],
) -> tuple[str | None, int | None, tuple[float, float, float, float] | None]:
    for page in artwork.pages:
        for block in page.text_blocks:
            if any(term in block.text.casefold() for term in terms):
                return block.text, page.page_number, block.bbox
    for line in artwork.extracted_text.splitlines():
        if any(term in line.casefold() for term in terms):
            page_number = 1 if artwork.page_count == 1 else None
            return line.strip(), page_number, None
    return None, None, None


def semantic_status(score: float) -> FindingStatus:
    """Map retrieval scores for legacy callers; never use as compliance proof."""
    if score < 0.40:
        return FindingStatus.FAIL
    if score > 0.70:
        return FindingStatus.PASS
    return FindingStatus.REVIEW


def evaluate_rules(
    artwork: ArtworkData, rules: list[RegulatoryRule]
) -> list[ComplianceFinding]:
    """Evaluate structured rules and record semantic evidence for the rest.

    Semantic rules follow the configured 40% / 70% threshold policy.
    Conditions use the portable form ``{'field': 'net_quantity', 'required':
    True}``; callers can add more deterministic validators as rule types grow.
    """
    findings: list[ComplianceFinding] = []
    artwork_text = artwork.extracted_text.strip()
    artwork_embedding = embed_text(artwork_text)
    for rule in rules:
        condition = rule.condition or {}
        field = condition.get("field")
        required = condition.get("required") is True
        check_id = f"RULE-{rule.rule_id}"
        if required and isinstance(field, str):
            aliases = {
                "net_quantity": ("net quantity", "net wt", "net weight"),
                "ingredients": ("ingredients",),
                "allergen": ("allergen", "contains"),
                "manufacturer_address": ("address", "manufactured by"),
                "licence_number": ("licence", "license", "lic. no"),
            }
            field_aliases = aliases.get(field, (field.casefold(),))
            present = any(term in artwork_text.casefold() for term in field_aliases)
            if not artwork_text:
                status = FindingStatus.REVIEW
                explanation = (
                    f"Cannot verify mandatory {field}; artwork text is unavailable."
                )
            elif present:
                status = FindingStatus.PASS
                explanation = f"Artwork contains evidence for mandatory {field}."
            else:
                status = FindingStatus.FAIL
                explanation = f"Artwork lacks evidence for mandatory {field}."
            artwork_quote, artwork_page, artwork_bbox = _artwork_field_evidence(
                artwork,
                tuple(term.casefold() for term in field_aliases),
            )
            evidence = [
                _rule_citation(rule),
                f"Rule text: {rule.description}",
            ]
            if artwork_quote is not None:
                page = f", page {artwork_page}" if artwork_page is not None else ""
                evidence.append(
                    f"Artwork citation: {artwork.filename}{page}; "
                    f'quote: "{artwork_quote}"'
                )
            else:
                evidence.append(
                    f"Artwork reviewed: {artwork.filename}; "
                    f"no extracted evidence for {field}."
                )
            findings.append(
                ComplianceFinding(
                    check_id=check_id,
                    rule_id=rule.rule_id,
                    status=status,
                    severity=FindingSeverity.HIGH
                    if status == FindingStatus.FAIL
                    else None,
                    explanation=explanation,
                    evidence=evidence,
                    artwork_page=artwork_page,
                    artwork_bbox=artwork_bbox,
                )
            )
            continue
        score = (
            cosine_similarity(artwork_embedding, embed_text(_rule_text(rule)))
            if artwork_text
            else 0.0
        )
        # Retrieval similarity ranks source material; it is not compliance proof.
        status = FindingStatus.REVIEW
        findings.append(
            ComplianceFinding(
                check_id=check_id,
                rule_id=rule.rule_id,
                status=status,
                severity=None,
                explanation=(
                    "Retrieval relevance identifies this rule for human review; "
                    "it is not a compliance probability."
                ),
                evidence=[
                    f"Rule source: {rule.source_document}",
                    f"Rule: {rule.description}",
                ],
                similarity_score=round(score, 4),
                calibration_state="CONFIGURED",
            )
        )
    return findings


def decide_compliance(findings: list[ComplianceFinding]) -> DecisionRecord:
    if any(f.status == FindingStatus.FAIL for f in findings):
        return DecisionRecord(
            decision=ComplianceDecision.FAIL,
            rationale="At least one product or cited rule check failed.",
        )
    if any(f.status == FindingStatus.REVIEW for f in findings):
        return DecisionRecord(
            decision=ComplianceDecision.HUMAN_REVIEW,
            rationale=(
                "At least one finding needs human review or has unverified evidence."
            ),
        )
    return DecisionRecord(
        decision=ComplianceDecision.PASS,
        rationale="All evaluated product and rule checks passed with evidence.",
    )
