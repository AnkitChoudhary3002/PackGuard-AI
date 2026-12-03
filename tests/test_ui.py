import pytest

from packguard.ui import autofill_values, parse_rules


def test_parse_rules_accepts_rulebook_wrapper() -> None:
    rules = parse_rules(
        b'{"rules": [{"rule_id": "IN-001", "title": "Product Name", '
        b'"description": "Name must appear.", "jurisdiction": "IN", '
        b'"source_document": "standard.pdf", "source_page": 2}]}'
    )

    assert rules[0].rule_id == "IN-001"
    assert rules[0].source_document == "standard.pdf"


def test_parse_rules_rejects_non_rulebook_payload() -> None:
    with pytest.raises(ValueError, match="Rulebook JSON"):
        parse_rules(b'{"not_rules": []}')


def test_autofill_values_returns_detected_ocr_fields() -> None:
    values = autofill_values(
        """Product Name: Almond Peanut Crunch
Category: Health Snack
NET WT: 250g
Jurisdiction: India"""
    )

    assert values == {
        "product_name": "Almond Peanut Crunch",
        "category": "Health Snack",
        "net_quantity": "250g",
        "jurisdiction": "India",
    }
