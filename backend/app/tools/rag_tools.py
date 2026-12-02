"""RAG retrieval tools: VectorSearchTool, BM25SearchTool, HybridSearchTool, DocumentSearchTool, RerankerTool."""

from __future__ import annotations

from typing import Any

from app.core.security import sanitize_untrusted_text
from app.rag.bm25 import get_bm25_index
from app.rag.pipeline import hybrid_retrieve
from app.rag.reranker import get_reranker
from app.rag.vector_store import get_vector_store
from app.schemas.tools import DocumentSearchInput, SourceItem, ToolExecutionOutput
from app.tools.base import BaseTool


def _chunks_to_items(hits: list[dict[str, Any]], source_type: str) -> list[SourceItem]:
    items: list[SourceItem] = []
    for h in hits:
        filename = h.get("filename", "document")
        page = h.get("page_number", 1)
        text = h.get("text", "")
        items.append(
            SourceItem(
                source_type=source_type,
                title=f"{filename} (p.{page})",
                url=h.get("source_url") or f"doc://{filename}#page={page}",
                snippet=text[:1200],
                content=sanitize_untrusted_text(text, source_label=f"{filename}#p{page}"),
                score=float(h.get("score", 0.0)),
                metadata={
                    "document_id": h.get("document_id"),
                    "filename": filename,
                    "page_number": page,
                    "chunk_id": h.get("chunk_id"),
                    "created_at": h.get("created_at"),
                },
            )
        )
    return items


class VectorSearchTool(BaseTool):
    name = "vector_search"
    description = "Semantic vector search across uploaded documents in Qdrant."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = DocumentSearchInput(**kwargs)
        hits = get_vector_store().search(
            params.query, top_k=params.top_k, filename_filter=params.filename_filter
        )
        items = _chunks_to_items(hits, "vector_search")
        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(i.snippet for i in items),
            error=None if items else "No semantic matches found in knowledge base.",
        )


class BM25SearchTool(BaseTool):
    name = "bm25_search"
    description = "Exact keyword BM25 search across uploaded documents."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = DocumentSearchInput(**kwargs)
        hits = get_bm25_index().search(
            params.query, top_k=params.top_k, filename_filter=params.filename_filter
        )
        items = _chunks_to_items(hits, "bm25_search")
        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(i.snippet for i in items),
            error=None if items else "No BM25 keyword matches found in knowledge base.",
        )


class HybridSearchTool(BaseTool):
    name = "hybrid_search"
    description = "Hybrid Qdrant + BM25 + RRF + Reranker retrieval across uploaded documents."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = DocumentSearchInput(**kwargs)
        hits = hybrid_retrieve(
            params.query,
            top_k=params.top_k,
            filename_filter=params.filename_filter,
            use_reranker=params.use_reranker,
        )
        items = _chunks_to_items(hits, "hybrid_rag")
        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(f"[{i.title}] {i.snippet}" for i in items),
            error=None if items else "No documents indexed or no relevant hybrid matches found.",
        )


class DocumentSearchTool(HybridSearchTool):
    name = "document_search"
    description = "Search uploaded documents with optional filename metadata filtering."


class RerankerTool(BaseTool):
    name = "reranker"
    description = "Rerank candidate passages against a query."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        query = str(kwargs.get("query", ""))
        passages = list(kwargs.get("passages", []))
        top_k = int(kwargs.get("top_k", 5))
        hits = get_reranker().rerank(query, passages, top_k=top_k)
        items = _chunks_to_items(hits, "reranked")
        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(i.snippet for i in items),
        )
