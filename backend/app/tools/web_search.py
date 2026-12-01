"""WebSearchTool using DuckDuckGo search (ddgs)."""

from __future__ import annotations

import asyncio
from typing import Any

from ddgs import DDGS

from app.core.security import sanitize_untrusted_text
from app.schemas.tools import SourceItem, ToolExecutionOutput, WebSearchInput
from app.tools.base import BaseTool


class WebSearchTool(BaseTool):
    name = "web_search"
    description = "Search the web and return titles, URLs, and snippets."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = WebSearchInput(**kwargs)

        def _search() -> list[dict[str, Any]]:
            with DDGS() as ddgs:
                return list(ddgs.text(params.query, max_results=params.max_results))

        raw_results = await asyncio.to_thread(_search)
        items: list[SourceItem] = []
        for idx, row in enumerate(raw_results, start=1):
            title = str(row.get("title") or "Untitled")
            url = str(row.get("href") or row.get("url") or "")
            body = str(row.get("body") or row.get("snippet") or "")
            items.append(
                SourceItem(
                    source_type="web_search",
                    title=title,
                    url=url,
                    snippet=body,
                    content=sanitize_untrusted_text(body, source_label=url or "web_search"),
                    score=round(1.0 / idx, 4),
                )
            )

        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(f"[{i.title}]({i.url})\n{i.snippet}" for i in items),
            error=None if items else f"No web search results found for query: {params.query}",
            metadata={"query": params.query, "count": len(items)},
        )
