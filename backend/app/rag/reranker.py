"""Passage reranker using BGE CrossEncoder when available, with lexical overlap fallback."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RerankerService:
    """Re-scores retrieved passages against the user query."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.reranker_model
        self._cross_encoder = None
        if settings.use_reranker:
            try:
                from sentence_transformers import CrossEncoder  # type: ignore

                self._cross_encoder = CrossEncoder(self.model_name)
                logger.info("reranker_loaded", model=self.model_name)
            except Exception as exc:
                logger.warning("reranker_unavailable_using_lexical_fallback", reason=str(exc))

    def rerank(self, query: str, items: list[dict[str, Any]], top_k: int = 5) -> list[dict[str, Any]]:
        if not items:
            return []
        if self._cross_encoder is not None:
            pairs = [(query, it.get("text", "")) for it in items]
            scores = self._cross_encoder.predict(pairs)
            rescored = []
            for it, sc in zip(items, scores):
                copy = dict(it)
                copy["rerank_score"] = float(sc)
                copy["score"] = float(sc)
                rescored.append(copy)
            rescored.sort(key=lambda x: x["rerank_score"], reverse=True)
            return rescored[:top_k]

        q_terms = set(re.findall(r"[a-z0-9_]+", query.lower()))
        rescored = []
        for it in items:
            doc_terms = set(re.findall(r"[a-z0-9_]+", it.get("text", "").lower()))
            overlap = len(q_terms & doc_terms) / max(len(q_terms), 1)
            combined = 0.6 * float(it.get("score", 0.0)) + 0.4 * overlap
            copy = dict(it)
            copy["rerank_score"] = round(combined, 4)
            copy["score"] = round(combined, 4)
            rescored.append(copy)
        rescored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return rescored[:top_k]


@lru_cache
def get_reranker() -> RerankerService:
    return RerankerService()
