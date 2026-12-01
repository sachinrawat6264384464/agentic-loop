"""Qdrant vector store wrapper (supports remote Qdrant server or local embedded storage)."""

from __future__ import annotations

import atexit
import uuid
from functools import lru_cache
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, PointStruct, VectorParams

from app.core.config import get_settings
from app.core.logging import get_logger
from app.rag.embeddings import get_embedding_service

logger = get_logger(__name__)


class VectorStoreService:
    """Manages Qdrant collection creation, upsert, and filtered vector search."""

    def __init__(self) -> None:
        settings = get_settings()
        self.collection_name = settings.qdrant_collection
        self.embedder = get_embedding_service()
        if settings.qdrant_url:
            self.client = QdrantClient(url=settings.qdrant_url)
            self.mode = f"remote:{settings.qdrant_url}"
        else:
            settings.qdrant_path.mkdir(parents=True, exist_ok=True)
            self.client = QdrantClient(path=str(settings.qdrant_path))
            self.mode = f"embedded:{settings.qdrant_path}"
        atexit.register(self._safe_close)
        self._ensure_collection()

    def _safe_close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass

    def _ensure_collection(self) -> None:
        collections = {c.name for c in self.client.get_collections().collections}
        if self.collection_name not in collections:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=self.embedder.dim, distance=Distance.COSINE),
            )
            logger.info("qdrant_collection_created", collection=self.collection_name, mode=self.mode)

    def upsert_chunks(self, chunks: list[dict[str, Any]]) -> int:
        if not chunks:
            return 0
        texts = [c["text"] for c in chunks]
        vectors = self.embedder.embed_texts(texts)
        points = []
        for chunk, vec in zip(chunks, vectors):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk["chunk_id"]))
            points.append(
                PointStruct(
                    id=point_id,
                    vector=vec,
                    payload=chunk,
                )
            )
        self.client.upsert(collection_name=self.collection_name, points=points)
        return len(points)

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filename_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        query_vec = self.embedder.embed_query(query)
        q_filter = None
        if filename_filter:
            q_filter = Filter(
                must=[FieldCondition(key="filename", match=MatchValue(value=filename_filter))]
            )
        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vec,
            query_filter=q_filter,
            limit=top_k,
        ).points
        hits: list[dict[str, Any]] = []
        for pt in results:
            payload = dict(pt.payload or {})
            payload["score"] = float(pt.score)
            hits.append(payload)
        return hits


@lru_cache
def get_vector_store() -> VectorStoreService:
    return VectorStoreService()
