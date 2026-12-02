"""Hybrid retrieval pipeline: Vector + BM25 + Reciprocal Rank Fusion + Reranking."""

from __future__ import annotations

from typing import Any

from app.rag.bm25 import get_bm25_index
from app.rag.reranker import get_reranker
from app.rag.vector_store import get_vector_store


def reciprocal_rank_fusion(
    vector_hits: list[dict[str, Any]],
    bm25_hits: list[dict[str, Any]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """Fuse vector and keyword rankings using Reciprocal Rank Fusion (RRF)."""
    fused: dict[str, dict[str, Any]] = {}
    rrf_scores: dict[str, float] = {}

    for rank, item in enumerate(vector_hits, start=1):
        cid = item["chunk_id"]
        fused[cid] = dict(item)
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k + rank)

    for rank, item in enumerate(bm25_hits, start=1):
        cid = item["chunk_id"]
        if cid not in fused:
            fused[cid] = dict(item)
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k + rank)

    merged: list[dict[str, Any]] = []
    for cid, item in fused.items():
        item["rrf_score"] = round(rrf_scores[cid], 6)
        item["score"] = item["rrf_score"]
        merged.append(item)

    merged.sort(key=lambda x: x["rrf_score"], reverse=True)
    deduped: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    for item in merged:
        norm_text = " ".join(str(item.get("text", "")).split())
        if norm_text and norm_text in seen_texts:
            continue
        if norm_text:
            seen_texts.add(norm_text)
        deduped.append(item)
    return deduped


def hybrid_retrieve(
    query: str,
    *,
    top_k: int = 5,
    filename_filter: str | None = None,
    use_reranker: bool = True,
) -> list[dict[str, Any]]:
    vec_hits = get_vector_store().search(
        query, top_k=max(top_k * 2, 8), filename_filter=filename_filter
    )
    bm25_hits = get_bm25_index().search(
        query, top_k=max(top_k * 2, 8), filename_filter=filename_filter
    )
    fused = reciprocal_rank_fusion(vec_hits, bm25_hits)
    if use_reranker and fused:
        return get_reranker().rerank(query, fused[: top_k * 2], top_k=top_k)
    return fused[:top_k]
