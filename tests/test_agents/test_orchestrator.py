import pytest

from packguard.agents import run_compliance_workflow
from packguard.models import (
    ArtworkData,
    FindingStatus,
    ProductSpecification,
    RegulatoryRule,
)


def _rule(
    rule_id: str,
    jurisdiction: str,
    title: str,
    source_page: int,
) -> RegulatoryRule:
    return RegulatoryRule(
        rule_id=rule_id,
        title=title,
        description=f"{title} must appear on packaging.",
        jurisdiction=jurisdiction,
        source_document="packaging-standard.pdf",
        source_page=source_page,
        source_section="4.2",
    )


def test_workflow_validates_product_and_returns_source_backed_candidates() -> None:
    artwork = ArtworkData(
        filename="label.pdf",
        page_count=1,
        extracted_text="Example Snack | Net Quantity: 500 g",
    )
    product = ProductSpecification(
        product_name="Example Snack",
        category="Food",
        net_quantity="500g",
    )
    rules = [
        _rule("IN-001", "IN", "Net Quantity", 4),
        _rule("EU-001", "EU", "Net Quantity", 9),
    ]

    result = run_compliance_workflow(
        artwork=artwork,
        product=product,
        rules=rules,
        jurisdiction="IN",
        rule_query="net quantity",
    )

    assert [finding.status for finding in result.findings] == [
        FindingStatus.PASS,
        FindingStatus.PASS,
    ]
    assert [rule.rule_id for rule in result.candidate_rules] == ["IN-001"]
    assert result.candidate_rules[0].source_document == "packaging-standard.pdf"
    assert result.candidate_rules[0].source_page == 4
    assert all(finding.rule_id is None for finding in result.findings)


def test_workflow_preserves_review_when_artwork_text_is_unavailable() -> None:
    result = run_compliance_workflow(
        artwork=ArtworkData(filename="scan.pdf", page_count=1),
        product=ProductSpecification(product_name="Example Snack", category="Food"),
        rules=[_rule("IN-001", "IN", "Product Name", 4)],
        jurisdiction="IN",
    )

    assert result.findings[0].status == FindingStatus.REVIEW
    assert result.candidate_rules[0].rule_id == "IN-001"


def test_workflow_requires_jurisdiction() -> None:
    with pytest.raises(ValueError, match="jurisdiction"):
        run_compliance_workflow(
            artwork=ArtworkData(filename="label.pdf", page_count=1),
            product=ProductSpecification(product_name="Example Snack", category="Food"),
            rules=[],
            jurisdiction="  ",
        )
