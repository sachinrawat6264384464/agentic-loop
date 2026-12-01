"""WebFetchTool with SSRF guard and readable HTML extraction."""

from __future__ import annotations

from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.core.security import sanitize_untrusted_text, validate_safe_url
from app.schemas.tools import SourceItem, ToolExecutionOutput, WebFetchInput
from app.tools.base import BaseTool


class WebFetchTool(BaseTool):
    name = "web_fetch"
    description = "Fetch a public web page safely (SSRF-guarded) and extract readable text."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = WebFetchInput(**kwargs)
        safe_url = validate_safe_url(params.url)

        headers = {"User-Agent": "AutonomousResearchAgent/0.1 (+https://localhost)"}
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(safe_url, headers=headers)
            resp.raise_for_status()
            # Re-validate final URL after redirects against SSRF
            validate_safe_url(str(resp.url))
            html = resp.text

        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript", "nav", "footer"]):
            tag.decompose()
        title = (soup.title.string.strip() if soup.title and soup.title.string else safe_url)[:300]
        text = " ".join(soup.get_text(" ", strip=True).split())[: params.max_chars]

        item = SourceItem(
            source_type="web_fetch",
            title=title,
            url=str(resp.url),
            snippet=text[:400],
            content=sanitize_untrusted_text(text, source_label=str(resp.url)),
            score=1.0,
        )
        return ToolExecutionOutput(
            tool_name=self.name,
            success=bool(text),
            items=[item] if text else [],
            raw_text=item.content,
            error=None if text else "Fetched page contained no extractable text.",
            metadata={"final_url": str(resp.url), "chars": len(text)},
        )
