"""Citation verification and report formatting tools."""

from __future__ import annotations

import re
from typing import Any

from app.schemas.tools import ToolExecutionOutput
from app.tools.base import BaseTool


class CitationVerificationTool(BaseTool):
    name = "citation_verification"
    description = "Verify claim-to-source grounding using retrieved evidence overlap."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        claims: list[str] = list(kwargs.get("claims", []))
        sources: list[dict[str, Any]] = list(kwargs.get("sources", []))

        results = []
        for claim in claims:
            c_tokens = set(re.findall(r"[a-z0-9]{3,}", claim.lower()))
            best_score = 0.0
            best_source = None
            for src in sources:
                haystack = f"{src.get('title', '')} {src.get('snippet', '')} {src.get('content', '')}".lower()
                s_tokens = set(re.findall(r"[a-z0-9]{3,}", haystack))
                if not c_tokens:
                    continue
                overlap = len(c_tokens & s_tokens) / len(c_tokens)
                if overlap > best_score:
                    best_score = overlap
                    best_source = src

            verified = best_score >= 0.35 and best_source is not None
            results.append(
                {
                    "claim": claim,
                    "verified": verified,
                    "confidence": round(best_score, 3),
                    "source_url": best_source.get("url", "") if best_source else "",
                    "source_title": best_source.get("title", "") if best_source else "",
                    "note": "Grounded in retrieved evidence" if verified else "Insufficient direct evidence overlap",
                }
            )

        return ToolExecutionOutput(
            tool_name=self.name,
            success=True,
            raw_text=str(results),
            metadata={"checks": results},
        )


class ReportGenerationTool(BaseTool):
    name = "report_generation"
    description = "Render structured Markdown research report with verified citations."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        title = str(kwargs.get("title", "Research Report"))
        body = str(kwargs.get("body", ""))
        sources: list[dict[str, Any]] = list(kwargs.get("sources", []))

        refs = []
        for idx, s in enumerate(sources, start=1):
            refs.append(f"{idx}. [{s.get('title', 'Source')}]({s.get('url', '')}) — `{s.get('source_type', 'source')}`")
        markdown = f"{body.strip()}\n\n## Verified Sources\n" + ("\n".join(refs) if refs else "_No external sources recorded._")
        return ToolExecutionOutput(
            tool_name=self.name,
            success=True,
            raw_text=markdown,
            metadata={"title": title, "source_count": len(sources)},
        )
