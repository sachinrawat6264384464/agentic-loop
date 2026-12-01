"""PDFReaderTool using PyMuPDF with page-number preservation and upload-dir boundary."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pymupdf

from app.core.config import get_settings
from app.core.exceptions import SecurityViolationError
from app.core.security import sanitize_untrusted_text
from app.schemas.tools import PDFReadInput, SourceItem, ToolExecutionOutput
from app.tools.base import BaseTool


class PDFReaderTool(BaseTool):
    name = "pdf_reader"
    description = "Extract page-numbered text from an uploaded PDF inside the sandboxed upload directory."

    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        params = PDFReadInput(**kwargs)
        settings = get_settings()
        upload_root = settings.upload_dir.resolve()
        candidate = (upload_root / Path(params.file_path).name).resolve()
        if not str(candidate).startswith(str(upload_root)):
            raise SecurityViolationError("Access outside upload directory is forbidden.")
        if not candidate.exists():
            return ToolExecutionOutput(
                tool_name=self.name,
                success=False,
                error=f"PDF not found in uploads: {candidate.name}",
            )

        items: list[SourceItem] = []
        texts: list[str] = []
        with pymupdf.open(str(candidate)) as doc:
            for idx, page in enumerate(doc, start=1):
                if idx > params.max_pages:
                    break
                page_text = (page.get_text("text") or "").strip()
                if not page_text:
                    page_text = f"[Page {idx}: scanned image / no embedded text]"
                texts.append(f"--- Page {idx} ---\n{page_text}")
                items.append(
                    SourceItem(
                        source_type="pdf",
                        title=f"{candidate.name} (Page {idx})",
                        url=f"upload://{candidate.name}#page={idx}",
                        snippet=page_text[:400],
                        content=sanitize_untrusted_text(page_text, source_label=f"{candidate.name}#p{idx}"),
                        score=1.0,
                        metadata={"filename": candidate.name, "page_number": idx},
                    )
                )

        return ToolExecutionOutput(
            tool_name=self.name,
            success=len(items) > 0,
            items=items,
            raw_text="\n\n".join(texts),
            metadata={"filename": candidate.name, "pages_read": len(items)},
        )
