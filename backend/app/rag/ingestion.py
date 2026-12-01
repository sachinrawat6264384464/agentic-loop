"""Document extraction, cleaning, chunking, and ingestion into Qdrant + BM25."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document as DocxDocument

from app.rag.bm25 import get_bm25_index
from app.rag.vector_store import get_vector_store


def clean_text(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, *, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return chunks


def extract_pages_from_file(file_path: Path) -> list[tuple[int, str]]:
    """Return list of (page_number, cleaned_text) from PDF, DOCX, TXT, or MD."""
    ext = file_path.suffix.lower()
    pages: list[tuple[int, str]] = []

    if ext == ".pdf":
        with pymupdf.open(str(file_path)) as doc:
            for idx, page in enumerate(doc, start=1):
                txt = clean_text(page.get_text("text") or "")
                if txt:
                    pages.append((idx, txt))
                else:
                    pages.append((idx, f"[Page {idx}: scanned or empty image page - no embedded text extracted]"))
    elif ext == ".docx":
        doc = DocxDocument(str(file_path))
        full = clean_text("\n".join(p.text for p in doc.paragraphs if p.text.strip()))
        if full:
            pages.append((1, full))
    else:
        txt = clean_text(file_path.read_text(encoding="utf-8", errors="ignore"))
        if txt:
            pages.append((1, txt))

    return pages


def ingest_document(
    *,
    file_path: Path,
    document_id: str | None = None,
    source_url: str = "",
) -> dict[str, Any]:
    """Extract, chunk, embed, and index a file into Qdrant and BM25."""
    doc_id = document_id or str(uuid.uuid4())
    pages = extract_pages_from_file(file_path)
    created_at = datetime.now(timezone.utc).isoformat()
    chunk_records: list[dict[str, Any]] = []

    for page_num, page_text in pages:
        for idx, piece in enumerate(chunk_text(page_text)):
            chunk_records.append(
                {
                    "document_id": doc_id,
                    "filename": file_path.name,
                    "page_number": page_num,
                    "chunk_id": f"{doc_id}:p{page_num}:c{idx}",
                    "source_url": source_url,
                    "created_at": created_at,
                    "text": piece,
                }
            )

    if chunk_records:
        get_vector_store().upsert_chunks(chunk_records)
        get_bm25_index().add_chunks(chunk_records)

    return {
        "document_id": doc_id,
        "filename": file_path.name,
        "page_count": len(pages),
        "chunk_count": len(chunk_records),
    }
