import pytest

from packguard.ui import parse_rules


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
