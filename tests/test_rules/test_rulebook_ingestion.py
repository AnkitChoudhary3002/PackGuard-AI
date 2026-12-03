from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pymupdf
import pytest

from packguard.rules import (
    RegulatoryRule,
    ingest_rulebook_pdf,
    load_rules_from_json,
    retrieve_rules,
)


def _make_pdf(path: Path) -> None:
    document: Any = pymupdf.open()
    first_page: Any = document.new_page()
    first_page.insert_text(
        (72, 72),
        "1.1 Net Quantity Declaration: Net quantity must appear on front panel.",
    )
    first_page.insert_text(
        (72, 96), "1.2 Manufacturer Address: Full manufacturer address is required."
    )
    second_page: Any = document.new_page()
    second_page.insert_text(
        (72, 72), "2.1 Batch Identification: Batch number must be legible."
    )
    document.save(path)
    document.close()


def test_load_rules_from_json_validates_records_and_sources(tmp_path: Path) -> None:
    path = tmp_path / "rules.json"
    path.write_text(
        json.dumps(
            {
                "rules": [
                    {
                        "rule_id": "GEN-001",
                        "title": "Net quantity",
                        "description": "Must be visible.",
                        "jurisdiction": "IN",
                        "source_document": "guidance.pdf",
                        "source_page": 2,
                        "source_section": "4.2",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    rules = load_rules_from_json(path)

    assert rules[0].source_document == "guidance.pdf"
    assert rules[0].source_page == 2
    assert rules[0].source_section == "4.2"


def test_load_rules_from_json_rejects_missing_malformed_and_invalid(
    tmp_path: Path,
) -> None:
    with pytest.raises(FileNotFoundError):
        load_rules_from_json(tmp_path / "missing.json")
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        load_rules_from_json(malformed)
    invalid = tmp_path / "invalid.json"
    invalid.write_text(json.dumps([{"rule_id": "R-1"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="validation failed"):
        load_rules_from_json(invalid)


def test_ingest_rulebook_pdf_preserves_page_and_section_metadata(
    tmp_path: Path,
) -> None:
    path = tmp_path / "rulebook.pdf"
    _make_pdf(path)

    rules = ingest_rulebook_pdf(
        path,
        jurisdiction="IN",
        source_document="Packaging Standard",
        rule_id_prefix="STD",
    )

    assert [rule.rule_id for rule in rules] == ["STD-001", "STD-002", "STD-003"]
    assert [(rule.source_page, rule.source_section) for rule in rules] == [
        (1, "1.1"),
        (1, "1.2"),
        (2, "2.1"),
    ]
    assert all(rule.source_document == "Packaging Standard" for rule in rules)


def test_ingest_rulebook_pdf_rejects_invalid_and_textless_files(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.pdf"
    invalid.write_bytes(b"not a PDF")
    with pytest.raises(ValueError, match="Unable to open PDF"):
        ingest_rulebook_pdf(invalid, jurisdiction="IN")

    blank = tmp_path / "blank.pdf"
    document: Any = pymupdf.open()
    document.new_page()
    document.save(blank)
    document.close()
    with pytest.raises(ValueError, match="No extractable text rules"):
        ingest_rulebook_pdf(blank, jurisdiction="IN")


def test_retrieve_rules_filters_and_preserves_source_metadata() -> None:
    rules = [
        RegulatoryRule(
            rule_id="R-01",
            title="Net Weight",
            description="Net weight must match the product specification.",
            jurisdiction="IN",
            source_document="a.pdf",
            source_page=3,
            source_section="2.1",
        ),
        RegulatoryRule(
            rule_id="R-02",
            title="Ingredient List",
            description="Ingredients must be ordered by weight.",
            jurisdiction="EU",
            source_document="b.pdf",
            source_page=7,
            source_section="5.4",
        ),
    ]

    matches = retrieve_rules(rules, query="net weight", jurisdiction="IN")

    assert [rule.rule_id for rule in matches] == ["R-01"]
    assert matches[0].source_document == "a.pdf"
    assert matches[0].source_page == 3
    assert matches[0].source_section == "2.1"
