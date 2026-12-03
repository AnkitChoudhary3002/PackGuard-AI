from __future__ import annotations

from collections.abc import Sequence

from packguard.rules.rules import RegulatoryRule

_INDIA = {"in", "india"}
_USA = {"us", "usa", "united states", "united states of america"}


def canonical_jurisdiction(jurisdiction: str) -> str:
    """Return the regulatory source identifier for a supported market."""
    value = jurisdiction.strip().casefold()
    if value in _INDIA:
        return "FSSAI"
    if value in _USA:
        return "FDA"
    return jurisdiction.strip().upper()


def route_rule_sources(
    rules: Sequence[RegulatoryRule], jurisdiction: str
) -> list[RegulatoryRule]:
    """Select market rules plus company rules, retaining their metadata."""
    if not jurisdiction.strip():
        raise ValueError("jurisdiction must be a non-empty string.")
    target = canonical_jurisdiction(jurisdiction).casefold()
    aliases = {jurisdiction.strip().casefold(), target}
    if target == "fssai":
        aliases |= _INDIA
    elif target == "fda":
        aliases |= _USA
    return [
        rule
        for rule in rules
        if rule.source_type == "company" or rule.jurisdiction.casefold() in aliases
    ]
