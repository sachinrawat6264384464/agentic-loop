"""Pydantic schemas for tool inputs and outputs."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class SourceItem(BaseModel):
    """Normalized source record returned by web or RAG tools."""

    source_type: str  # web_search | web_fetch | pdf | rag
    title: str
    url: str = ""
    snippet: str
    content: str = ""
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolExecutionOutput(BaseModel):
    """Standardized envelope returned by every modular tool."""

    tool_name: str
    success: bool
    items: list[SourceItem] = Field(default_factory=list)
    raw_text: str = ""
    error: str | None = None
    duration_ms: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebSearchInput(BaseModel):
    query: str = Field(..., min_length=2, max_length=400)
    max_results: int = Field(default=5, ge=1, le=15)


class WebFetchInput(BaseModel):
    url: str = Field(..., min_length=8, max_length=2000)
    max_chars: int = Field(default=8000, ge=500, le=30000)


class PDFReadInput(BaseModel):
    file_path: str
    max_pages: int = Field(default=25, ge=1, le=200)


class DocumentSearchInput(BaseModel):
    query: str = Field(..., min_length=2, max_length=400)
    top_k: int = Field(default=5, ge=1, le=20)
    filename_filter: str | None = None
    use_reranker: bool = True
