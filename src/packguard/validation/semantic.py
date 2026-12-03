from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    FindingSeverity,
    FindingStatus,
)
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


def _rule_text(rule: RegulatoryRule) -> str:
    return f"{rule.title} {rule.description}"


def semantic_status(score: float) -> FindingStatus:
    """Apply the approved 40% / 70% semantic decision policy."""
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
                    f"Cannot verify mandatory {field}; "
                    "artwork text is unavailable."
                )
            elif present:
                status = FindingStatus.PASS
                explanation = f"Artwork contains evidence for mandatory {field}."
            else:
                status = FindingStatus.FAIL
                explanation = f"Artwork lacks evidence for mandatory {field}."
            findings.append(
                ComplianceFinding(
                    check_id=check_id,
                    rule_id=rule.rule_id,
                    status=status,
                    severity=FindingSeverity.HIGH
                    if status == FindingStatus.FAIL
                    else None,
                    explanation=explanation,
                    evidence=[
                        f"Rule source: {rule.source_document}",
                        f"Rule: {rule.description}",
                    ],
                )
            )
            continue
        score = (
            cosine_similarity(artwork_embedding, embed_text(_rule_text(rule)))
            if artwork_text
            else 0.0
        )
        status = semantic_status(score)
        findings.append(
            ComplianceFinding(
                check_id=check_id,
                rule_id=rule.rule_id,
                status=status,
                severity=FindingSeverity.HIGH if status == FindingStatus.FAIL else None,
                explanation=(
                    "Semantic score is below the 40% failure threshold."
                    if status == FindingStatus.FAIL
                    else "Semantic score is above the 70% pass threshold."
                    if status == FindingStatus.PASS
                    else "Semantic score is in the 40%-70% human-review band."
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
            rationale="A deterministic check or semantic score below 40% failed.",
        )
    if any(f.status == FindingStatus.REVIEW for f in findings):
        return DecisionRecord(
            decision=ComplianceDecision.HUMAN_REVIEW,
            rationale="At least one finding is in the 40%-70% human-review band.",
        )
    return DecisionRecord(
        decision=ComplianceDecision.PASS,
        rationale="All deterministic checks passed and semantic scores exceed 70%.",
    )
