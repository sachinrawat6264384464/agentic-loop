"""Embedding generator with BGE SentenceTransformers support and lightweight local fallback."""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
DEFAULT_DIM = 384


class EmbeddingService:
    """Generates normalized dense embeddings for text chunks and queries."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._model = None
        self.dim = DEFAULT_DIM
        self.backend = "hashing-fallback"
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(self.model_name)
            self.dim = int(self._model.get_sentence_embedding_dimension() or DEFAULT_DIM)
            self.backend = f"sentence-transformers:{self.model_name}"
            logger.info("embedding_backend_loaded", backend=self.backend, dim=self.dim)
        except Exception as exc:
            logger.warning(
                "sentence_transformers_unavailable_using_fallback",
                reason=str(exc),
                dim=self.dim,
            )

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._model is not None:
            vectors = self._model.encode(texts, normalize_embeddings=True)
            return [v.tolist() for v in vectors]
        return [self._hash_embed(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self.embed_texts([query])[0]

    def _hash_embed(self, text: str) -> list[float]:
        """Deterministic 384-d token + char-trigram feature hashing fallback."""
        vec = [0.0] * self.dim
        tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
        for tok in tokens:
            idx = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
            for i in range(max(0, len(tok) - 2)):
                tri = tok[i : i + 3]
                tidx = int(hashlib.md5(tri.encode("utf-8")).hexdigest(), 16) % self.dim
                vec[tidx] += 0.35
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
