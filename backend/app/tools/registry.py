"""Controlled tool registry with permission checks and safe lookup."""

from __future__ import annotations

from app.tools.base import BaseTool
from app.tools.citation_tool import CitationVerificationTool, ReportGenerationTool
from app.tools.pdf_reader import PDFReaderTool
from app.tools.rag_tools import (
    BM25SearchTool,
    DocumentSearchTool,
    HybridSearchTool,
    RerankerTool,
    VectorSearchTool,
)
from app.tools.web_fetch import WebFetchTool
from app.tools.web_search import WebSearchTool


class ToolRegistry:
    """Explicit allow-listed registry of research tools."""

    def __init__(self) -> None:
        tools: list[BaseTool] = [
            WebSearchTool(),
            WebFetchTool(),
            PDFReaderTool(),
            DocumentSearchTool(),
            VectorSearchTool(),
            BM25SearchTool(),
            HybridSearchTool(),
            RerankerTool(),
            CitationVerificationTool(),
            ReportGenerationTool(),
        ]
        self._tools: dict[str, BaseTool] = {t.name: t for t in tools}

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def list_names(self) -> list[str]:
        return sorted(self._tools.keys())

    def describe_all(self) -> list[dict[str, object]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "requires_hitl": t.requires_hitl,
            }
            for t in self._tools.values()
        ]


_registry = ToolRegistry()


def get_tool_registry() -> ToolRegistry:
    return _registry
