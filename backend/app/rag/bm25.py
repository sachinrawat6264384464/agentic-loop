"""BM25 keyword search index backed by a lightweight JSON chunk store."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from app.core.config import get_settings


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.lower())


class BM25IndexService:
    """Keyword retrieval over ingested document chunks."""

    def __init__(self, store_path: Path | None = None) -> None:
        settings = get_settings()
        self.store_path = store_path or (settings.qdrant_path.parent / "bm25_chunks.json")
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.chunks: list[dict[str, Any]] = []
        self._bm25: BM25Okapi | None = None
        self._load()

    def _load(self) -> None:
        if self.store_path.exists():
            try:
                self.chunks = json.loads(self.store_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.chunks = []
        self._rebuild()

    def _save(self) -> None:
        self.store_path.write_text(json.dumps(self.chunks, ensure_ascii=False), encoding="utf-8")

    def _rebuild(self) -> None:
        if not self.chunks:
            self._bm25 = None
            return
        tokenized = [_tokenize(c.get("text", "")) for c in self.chunks]
        self._bm25 = BM25Okapi(tokenized)

    def add_chunks(self, new_chunks: list[dict[str, Any]]) -> None:
        existing_ids = {c["chunk_id"] for c in self.chunks}
        added = False
        for c in new_chunks:
            if c["chunk_id"] not in existing_ids:
                self.chunks.append(c)
                existing_ids.add(c["chunk_id"])
                added = True
        if added:
            self._save()
            self._rebuild()

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        filename_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        if not self.chunks or self._bm25 is None:
            return []
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        scores = self._bm25.get_scores(q_tokens)
        scored_items = []
        for idx, score in enumerate(scores):
            chunk = self.chunks[idx]
            if filename_filter and chunk.get("filename") != filename_filter:
                continue
            if score > 0:
                item = dict(chunk)
                item["score"] = float(score)
                scored_items.append(item)
        scored_items.sort(key=lambda x: x["score"], reverse=True)
        return scored_items[:top_k]


@lru_cache
def get_bm25_index() -> BM25IndexService:
    return BM25IndexService()
