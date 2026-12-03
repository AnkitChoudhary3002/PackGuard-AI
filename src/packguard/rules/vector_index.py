from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

from packguard.rules.rules import RegulatoryRule

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_DIMENSIONS = 256


def embed_text(text: str) -> list[float]:
    """Create a deterministic local hashed embedding without a cloud model.

    This is deliberately a retrieval aid, never compliance proof.  It keeps
    the application usable offline and can be replaced by an approved model
    without changing the index or evaluation interfaces.
    """
    vector = [0.0] * _DIMENSIONS
    for token in _TOKEN_RE.findall(text.casefold()):
        slot = int(hashlib.sha256(token.encode()).hexdigest(), 16) % _DIMENSIONS
        vector[slot] += 1.0
    length = math.sqrt(sum(value * value for value in vector))
    return [value / length for value in vector] if length else vector


def cosine_similarity(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


class LocalVectorIndex:
    """Small JSON-persisted vector index for normalized rule chunks."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else None
        self.records: list[dict[str, Any]] = []
        if self.path is not None and self.path.is_file():
            self.records = json.loads(self.path.read_text(encoding="utf-8"))

    def build(self, rules: list[RegulatoryRule]) -> None:
        self.records = [
            {
                "rule": rule.model_dump(mode="json"),
                "embedding": embed_text(
                    f"{rule.title} {rule.description} {rule.rule_type}"
                ),
            }
            for rule in rules
        ]
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.records), encoding="utf-8")

    def search(
        self, query: str, limit: int | None = None
    ) -> list[tuple[RegulatoryRule, float]]:
        query_embedding = embed_text(query)
        scored = [
            (
                RegulatoryRule.model_validate(item["rule"]),
                cosine_similarity(query_embedding, item["embedding"]),
            )
            for item in self.records
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit] if limit is not None else scored
