import pytest
from pydantic import ValidationError

from packguard.models import (
    ArtworkData,
    ComplianceFinding,
    FindingSeverity,
    FindingStatus,
    ProductSpecification,
    RegulatoryRule,
)


def test_artwork_data_valid():
    artwork = ArtworkData(
        filename="product_label.pdf",
        page_count=2,
        extracted_text="Product Name: Example",
    )

    assert artwork.page_count == 2
    assert artwork.filename == "product_label.pdf"


def test_artwork_data_rejects_invalid_page_count():
    with pytest.raises(ValidationError):
        ArtworkData(filename="label.pdf", page_count=0)


def test_regulatory_rule_valid():
    rule = RegulatoryRule(
        rule_id="RULE-001",
        title="Label requirement",
        description="Required information must be present.",
        jurisdiction="India",
        source_document="regulations.pdf",
        source_page=12,
    )

    assert rule.rule_id == "RULE-001"
    assert rule.source_page == 12


def test_product_specification_valid():
    product = ProductSpecification(
        product_name="Example Product",
        category="Food",
        net_quantity="500 g",
        manufacturer="Example Manufacturer",
        ingredients=["Ingredient A", "Ingredient B"],
    )

    assert product.net_quantity == "500 g"
    assert len(product.ingredients) == 2


def test_product_ingredients_default_is_independent():
    first = ProductSpecification(
        product_name="Product A",
        category="Food",
    )
    second = ProductSpecification(
        product_name="Product B",
        category="Food",
    )

    first.ingredients.append("Ingredient A")

    assert second.ingredients == []


def test_compliance_finding_valid():
    finding = ComplianceFinding(
        check_id="CHECK-001",
        rule_id="RULE-001",
        status=FindingStatus.FAIL,
        severity=FindingSeverity.HIGH,
        explanation="Required information is missing.",
        evidence=["The required field was not found."],
        artwork_page=1,
    )

    assert finding.status == FindingStatus.FAIL
    assert finding.severity == FindingSeverity.HIGH


def test_compliance_finding_rejects_invalid_status():
    with pytest.raises(ValidationError):
        ComplianceFinding.model_validate(
            {
                "check_id": "CHECK-002",
                "status": "UNKNOWN",
                "explanation": "Invalid status test.",
            }
        )


def test_models_reject_unexpected_fields():
    with pytest.raises(ValidationError):
        ArtworkData.model_validate(
            {
                "filename": "label.pdf",
                "page_count": 1,
                "unexpected_field": "invalid",
            }
        )
