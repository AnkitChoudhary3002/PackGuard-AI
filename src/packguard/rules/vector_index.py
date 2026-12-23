from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, cast

from packguard.rules.rules import RegulatoryRule

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_DIMENSIONS = 256
LOCAL_EMBEDDING_MODEL = "local-hashed-token-v1"
_INDEX_FORMAT_VERSION = 1
Embedder = Callable[[Sequence[str]], list[list[float]]]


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

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        embedding_model: str = LOCAL_EMBEDDING_MODEL,
        embedder: Embedder | None = None,
    ) -> None:
        self.path = Path(path) if path is not None else None
        self.embedding_model = embedding_model
        self.embedder = embedder
        self.records: list[dict[str, Any]] = []
        self.metadata: dict[str, Any] = {"embedding_model": embedding_model}
        if self.path is not None and self.path.is_file():
            payload: Any = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(payload, list):
                # Compatibility with indexes created before metadata was added.
                self.records = cast(list[dict[str, Any]], payload)
            elif isinstance(payload, dict):
                envelope = cast(dict[str, Any], payload)
                raw_records = envelope.get("records")
                raw_metadata = envelope.get("metadata")
                if not isinstance(raw_records, list) or not isinstance(
                    raw_metadata, dict
                ):
                    raise ValueError(
                        "Vector index envelope has invalid records or metadata."
                    )
                self.records = cast(list[dict[str, Any]], raw_records)
                self.metadata = cast(dict[str, Any], raw_metadata)
                stored_model = self.metadata.get("embedding_model")
                if stored_model != embedding_model:
                    raise ValueError(
                        "Vector index embedding model does not match the active model."
                    )
            else:
                raise ValueError(
                    "Vector index must contain records or an index envelope."
                )

    def build(
        self,
        rules: list[RegulatoryRule],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        texts = [f"{rule.title} {rule.description} {rule.rule_type}" for rule in rules]
        embeddings = self._embed_texts(texts)
        if len(embeddings) != len(rules):
            raise ValueError("Embedding provider returned an incomplete batch.")
        self.records = [
            {
                "rule": rule.model_dump(mode="json"),
                "embedding": embedding,
            }
            for rule, embedding in zip(rules, embeddings, strict=True)
        ]
        self.metadata = {
            **(metadata or {}),
            "format_version": _INDEX_FORMAT_VERSION,
            "embedding_model": self.embedding_model,
            "rule_count": len(rules),
        }
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps({"metadata": self.metadata, "records": self.records}),
                encoding="utf-8",
            )

    def search(
        self, query: str, limit: int | None = None
    ) -> list[tuple[RegulatoryRule, float]]:
        if not self.records:
            return []
        query_embedding = self._embed_texts([query])[0]
        scored = [
            (
                RegulatoryRule.model_validate(item["rule"]),
                cosine_similarity(query_embedding, item["embedding"]),
            )
            for item in self.records
        ]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit] if limit is not None else scored

    def _embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if self.embedder is not None:
            return self.embedder(texts)
        return [embed_text(text) for text in texts]
