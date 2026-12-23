"""Build source-traceable RAG indexes for bundled rules."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, cast

from packguard.rules.loader import ingest_rulebook_pdf, load_rules_from_json
from packguard.rules.rules import RegulatoryRule
from packguard.rules.vector_index import (
    LOCAL_EMBEDDING_MODEL,
    Embedder,
    LocalVectorIndex,
)

_REGULATORY_FOLDERS = {"fssai": "FSSAI", "fda": "FDA"}


def _source_fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_standard_rules(rulebook_root: str | Path) -> list[RegulatoryRule]:
    """Load bundled regulator and company rules with their source metadata."""
    root = Path(rulebook_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Rulebook directory not found: {root}")

    rules: list[RegulatoryRule] = []
    for folder, jurisdiction in _REGULATORY_FOLDERS.items():
        source_dir = root / folder
        if not source_dir.is_dir():
            continue
        for source_file in sorted(source_dir.iterdir()):
            if not source_file.is_file():
                continue
            if source_file.suffix.casefold() == ".pdf":
                rules.extend(
                    ingest_rulebook_pdf(
                        source_file,
                        jurisdiction=jurisdiction,
                        rule_id_prefix=jurisdiction,
                    )
                )
            elif source_file.suffix.casefold() == ".json":
                rules.extend(
                    rule.model_copy(update={"jurisdiction": jurisdiction})
                    for rule in load_rules_from_json(source_file)
                )

    company_dir = root / "company"
    if company_dir.is_dir():
        for source_file in sorted(company_dir.glob("*.json")):
            payload: Any = json.loads(source_file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(f"Invalid company rulebook: {source_file}")
            payload_dict = cast(dict[str, Any], payload)
            raw_rules = payload_dict.get("rules")
            if not isinstance(raw_rules, list):
                raise ValueError(f"Invalid company rulebook: {source_file}")
            book_status = payload_dict.get("status")
            approved = isinstance(book_status, str) and (
                book_status.casefold() in {"approved", "active"}
            )
            for raw_item in cast(list[Any], raw_rules):
                if not isinstance(raw_item, dict):
                    raise ValueError(f"Invalid company rule in {source_file}")
                item = cast(dict[str, Any], raw_item)
                requirement = item.get("requirement")
                if not isinstance(requirement, str) or not requirement.strip():
                    raise ValueError(f"Company rule has no requirement: {source_file}")
                interpretation = item.get("company_interpretation")
                description = requirement.strip()
                if isinstance(interpretation, str) and interpretation.strip():
                    description += " Company interpretation: " + interpretation.strip()
                if isinstance(book_status, str) and book_status:
                    description += f" Rulebook status: {book_status}."
                rule_id = item.get("rule_id")
                if not isinstance(rule_id, str) or not rule_id.strip():
                    raise ValueError(f"Company rule has no rule_id: {source_file}")
                category = item.get("category")
                source = item.get("source")
                check_type = item.get("check_type")
                rules.append(
                    RegulatoryRule(
                        rule_id=rule_id,
                        title=category if isinstance(category, str) else rule_id,
                        description=description,
                        jurisdiction="GLOBAL",
                        source_document=source_file.name,
                        source_section=source if isinstance(source, str) else None,
                        source_type="company",
                        mandatory=False,
                        rule_type=(
                            check_type
                            if approved and isinstance(check_type, str)
                            else "semantic"
                            if approved
                            else "review_only"
                        ),
                    )
                )

    if not rules:
        raise ValueError("No FSSAI, FDA, or company rules were found.")
    return rules


def build_standard_rule_index(
    rulebook_root: str | Path,
    index_path: str | Path,
    *,
    embedding_model: str = LOCAL_EMBEDDING_MODEL,
    embedder: Embedder | None = None,
) -> LocalVectorIndex:
    """Ingest bundled source files and persist a versioned local index.

    PDF pages are split into source-cited rule chunks by the existing rulebook
    parser. The returned index is retrieval infrastructure, not compliance
    evidence or a legal applicability decision.
    """
    root = Path(rulebook_root)
    if not root.is_dir():
        raise FileNotFoundError(f"Rulebook directory not found: {root}")

    rules = load_standard_rules(root)
    sources: list[dict[str, Any]] = []
    source_files: list[Path] = []
    for folder in _REGULATORY_FOLDERS:
        source_dir = root / folder
        if source_dir.is_dir():
            source_files.extend(
                path
                for path in sorted(source_dir.iterdir())
                if path.is_file() and path.suffix.casefold() in {".pdf", ".json"}
            )
    company_dir = root / "company"
    if company_dir.is_dir():
        source_files.extend(sorted(company_dir.glob("*.json")))

    for source_file in source_files:
        source_rules = [
            rule for rule in rules if rule.source_document == source_file.name
        ]
        if not source_rules and source_file.parent.name.casefold() in {
            folder.casefold() for folder in _REGULATORY_FOLDERS
        }:
            same_folder_sources = [
                path
                for path in source_file.parent.iterdir()
                if path.is_file() and path.suffix.casefold() in {".pdf", ".json"}
            ]
            if len(same_folder_sources) == 1:
                jurisdiction = _REGULATORY_FOLDERS[source_file.parent.name.casefold()]
                source_rules = [
                    rule for rule in rules if rule.jurisdiction == jurisdiction
                ]
        if source_rules:
            sources.append(
                {
                    "filename": str(source_file.relative_to(root)),
                    "jurisdiction": source_rules[0].jurisdiction,
                    "sha256": _source_fingerprint(source_file),
                    "rule_count": len(source_rules),
                }
            )

    index = LocalVectorIndex(
        index_path,
        embedding_model=embedding_model,
        embedder=embedder,
    )
    index.build(rules, metadata={"sources": sources})
    return index
