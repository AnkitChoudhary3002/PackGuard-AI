import pytest

from packguard.ui import autofill_values, parse_rules, reset_workflow_state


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


def test_reset_workflow_state_clears_previous_review_data() -> None:
    state: dict[str, object] = {
        "artwork_text": "Previous artwork",
        "product_name": "Previous product",
        "jurisdiction": "India",
        "rulebook_upload": object(),
        "extraction_notice": "Done",
        "extraction_error": "Old error",
    }

    reset_workflow_state(state)

    assert state["artwork_text"] == ""
    assert state["product_name"] == ""
    assert state["jurisdiction"] == ""
    assert "rulebook_upload" not in state
    assert "extraction_notice" not in state
    assert "extraction_error" not in state
