from __future__ import annotations

import re
from collections.abc import Sequence

from packguard.rules.rules import RegulatoryRule

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def retrieve_rules(
    rules: Sequence[RegulatoryRule],
    *,
    query: str | None = None,
    jurisdiction: str | None = None,
    source_document: str | None = None,
    source_section: str | None = None,
    limit: int | None = None,
) -> list[RegulatoryRule]:
    """Return source-backed candidate rules using metadata and keyword overlap.

    Retrieval does not determine legal applicability.
    """
    if limit is not None and limit < 1:
        raise ValueError("limit must be greater than or equal to 1.")

    filtered = list(rules)
    if jurisdiction is not None and jurisdiction.strip():
        target = jurisdiction.strip().casefold()
        filtered = [rule for rule in filtered if rule.jurisdiction.casefold() == target]
    if source_document is not None and source_document.strip():
        target = source_document.strip().casefold()
        filtered = [
            rule for rule in filtered if rule.source_document.casefold() == target
        ]
    if source_section is not None and source_section.strip():
        target = source_section.strip().casefold()
        filtered = [
            rule
            for rule in filtered
            if rule.source_section is not None
            and rule.source_section.casefold() == target
        ]

    if query is not None and query.strip():
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []
        scored: list[tuple[int, int, RegulatoryRule]] = []
        for index, rule in enumerate(filtered):
            tokens = _tokenize(
                f"{rule.rule_id} {rule.title} {rule.description} "
                f"{rule.source_section or ''}"
            )
            overlap = len(query_tokens & tokens)
            if overlap:
                scored.append((overlap, -index, rule))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        filtered = [rule for _, _, rule in scored]

    return filtered[:limit] if limit is not None else filtered
