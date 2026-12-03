from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

import pymupdf
from pydantic import TypeAdapter, ValidationError

from packguard.rules.rules import RegulatoryRule

_RULE_LIST_ADAPTER: TypeAdapter[list[RegulatoryRule]] = TypeAdapter(
    list[RegulatoryRule]
)
_SECTION_HEADING_RE = re.compile(
    r"^(?:section|clause|rule|article)?\s*(\d+(?:\.\d+)*)(?:[:.\-\)]\s*|\s+)(.+)$",
    re.IGNORECASE,
)


def load_rules_from_json(file_path: str | Path) -> list[RegulatoryRule]:
    """Load and validate structured regulatory rules from a JSON file."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Rulebook file not found: {path}")

    try:
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON rulebook file: {path}") from exc

    records: list[Any]
    if isinstance(payload, list):
        records = cast(list[Any], payload)
    elif isinstance(payload, dict):
        payload_dict = cast(dict[str, Any], payload)
        raw_rules = payload_dict.get("rules")
        if not isinstance(raw_rules, list):
            raise ValueError(
                "Rulebook JSON must be a list of rules or contain a 'rules' list."
            )
        records = cast(list[Any], raw_rules)
    else:
        raise ValueError(
            "Rulebook JSON must be a list of rules or contain a 'rules' list."
        )

    if not records:
        raise ValueError(f"Rulebook contains no rules: {path}")

    try:
        return _RULE_LIST_ADAPTER.validate_python(records)
    except ValidationError as exc:
        raise ValueError(f"Rulebook validation failed for {path}: {exc}") from exc


def ingest_rulebook_pdf(
    file_path: str | Path,
    *,
    jurisdiction: str,
    source_document: str | None = None,
    rule_id_prefix: str = "RULE",
) -> list[RegulatoryRule]:
    """Extract candidate rules from a text PDF while retaining source metadata.

    This function preserves source facts only; it does not decide whether a
    rule is legally applicable to a product or artwork.
    """
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDF rulebook not found: {path}")

    clean_jurisdiction = jurisdiction.strip()
    if not clean_jurisdiction:
        raise ValueError("Jurisdiction must be a non-empty string.")

    clean_prefix = rule_id_prefix.strip()
    if not clean_prefix:
        raise ValueError("rule_id_prefix must be a non-empty string.")

    doc_name = (
        source_document.strip()
        if source_document is not None and source_document.strip()
        else path.name
    )

    try:
        document: Any = pymupdf.open(path)
    except Exception as exc:
        raise ValueError(f"Unable to open PDF rulebook: {path}") from exc

    rules: list[RegulatoryRule] = []
    try:
        if bool(document.needs_pass):
            raise ValueError(
                f"Password-protected PDF rulebooks are not supported: {path}"
            )
        if int(document.page_count) == 0:
            raise ValueError(f"PDF rulebook has no pages: {path}")

        for page_index in range(int(document.page_count)):
            page: Any = document.load_page(page_index)
            lines = [
                line.strip()
                for line in str(page.get_text("text")).splitlines()
                if line.strip()
            ]
            paragraphs: list[str] = []
            current: list[str] = []
            for line in lines:
                if _SECTION_HEADING_RE.match(line) is not None and current:
                    paragraphs.append(" ".join(current))
                    current = [line]
                else:
                    current.append(line)
            if current:
                paragraphs.append(" ".join(current))

            for paragraph in paragraphs:
                match = _SECTION_HEADING_RE.match(paragraph)
                section = match.group(1).strip() if match is not None else None
                title = paragraph[:80]
                if match is not None and match.group(2).strip():
                    title = match.group(2).strip()[:120]
                rules.append(
                    RegulatoryRule(
                        rule_id=f"{clean_prefix}-{len(rules) + 1:03d}",
                        title=title,
                        description=paragraph,
                        jurisdiction=clean_jurisdiction,
                        source_document=doc_name,
                        source_page=page_index + 1,
                        source_section=section,
                    )
                )
    finally:
        document.close()

    if not rules:
        raise ValueError(f"No extractable text rules found in PDF rulebook: {path}")
    return rules


def ingest_rulebook_pdf_bytes(
    data: bytes,
    *,
    jurisdiction: str,
    source_document: str,
    rule_id_prefix: str = "RULE",
) -> list[RegulatoryRule]:
    """Ingest an uploaded text PDF without writing it to disk."""
    clean_jurisdiction = jurisdiction.strip()
    if not clean_jurisdiction:
        raise ValueError("Jurisdiction must be a non-empty string.")
    try:
        document: Any = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError("Unable to open uploaded PDF rulebook.") from exc
    rules: list[RegulatoryRule] = []
    try:
        for page_index in range(int(document.page_count)):
            lines = [
                line.strip()
                for line in str(
                    document.load_page(page_index).get_text("text")
                ).splitlines()
                if line.strip()
            ]
            for line in lines:
                match = _SECTION_HEADING_RE.match(line)
                rules.append(
                    RegulatoryRule(
                        rule_id=f"{rule_id_prefix}-{len(rules) + 1:03d}",
                        title=(match.group(2).strip() if match else line)[:120],
                        description=line,
                        jurisdiction=clean_jurisdiction,
                        source_document=source_document,
                        source_page=page_index + 1,
                        source_section=match.group(1).strip() if match else None,
                    )
                )
    finally:
        document.close()
    if not rules:
        raise ValueError("No extractable text rules found in uploaded PDF rulebook.")
    return rules
