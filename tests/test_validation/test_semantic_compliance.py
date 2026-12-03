from pathlib import Path

from packguard.agents import run_compliance_workflow
from packguard.models import (
    ArtworkData,
    FindingStatus,
    ProductSpecification,
    RegulatoryRule,
)
from packguard.rules import LocalVectorIndex, route_rule_sources
from packguard.validation import ComplianceDecision, semantic_status


def _rule(**overrides: object) -> RegulatoryRule:
    data: dict[str, object] = {
        "rule_id": "RULE-1",
        "title": "Net quantity declaration",
        "description": "Net quantity must appear on packaging.",
        "jurisdiction": "FSSAI",
        "source_document": "fssai.json",
        "condition": {"field": "net_quantity", "required": True},
    }
    data.update(overrides)
    return RegulatoryRule.model_validate(data)


def test_router_selects_india_regulations_and_company_rules() -> None:
    india = _rule()
    company = _rule(
        rule_id="COMPANY-1", jurisdiction="GLOBAL", source_type="company"
    )
    usa = _rule(rule_id="FDA-1", jurisdiction="FDA")

    routed = route_rule_sources([india, company, usa], "IN")
    assert [rule.rule_id for rule in routed] == [
        "RULE-1",
        "COMPANY-1",
    ]


def test_structured_missing_mandatory_field_fails() -> None:
    result = run_compliance_workflow(
        artwork=ArtworkData(filename="label.pdf", page_count=1, extracted_text="Snack"),
        product=ProductSpecification(product_name="Snack", category="Food"),
        rules=[_rule()],
        jurisdiction="India",
    )

    assert result.rule_findings[0].status == FindingStatus.FAIL
    assert result.rule_findings[0].rule_id == "RULE-1"
    assert result.decision is not None
    assert result.decision.decision == ComplianceDecision.FAIL


def test_semantic_threshold_policy() -> None:
    assert semantic_status(0.39) == FindingStatus.FAIL
    assert semantic_status(0.40) == FindingStatus.REVIEW
    assert semantic_status(0.70) == FindingStatus.REVIEW
    assert semantic_status(0.71) == FindingStatus.PASS


def test_semantic_rules_apply_the_threshold_policy() -> None:
    result = run_compliance_workflow(
        artwork=ArtworkData(
            filename="label.pdf", page_count=1, extracted_text="Snack net quantity"
        ),
        product=ProductSpecification(product_name="Snack", category="Food"),
        rules=[_rule(condition=None)],
        jurisdiction="India",
    )

    assert result.rule_findings[0].calibration_state == "CONFIGURED"
    assert result.decision is not None
    assert result.decision.decision == ComplianceDecision.HUMAN_REVIEW


def test_local_vector_index_persists_source_traceable_rules(tmp_path: Path) -> None:
    path = tmp_path / "rules-index.json"
    index = LocalVectorIndex(path)
    index.build([_rule()])

    restored = LocalVectorIndex(path)
    match, score = restored.search("net quantity", limit=1)[0]

    assert match.rule_id == "RULE-1"
    assert score > 0
