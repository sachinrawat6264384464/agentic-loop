"""Document upload & Hybrid RAG search endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import SecurityViolationError
from app.core.security import validate_upload_filename
from app.db import repository as repo
from app.db.models import User
from app.db.session import get_db
from app.rag.ingestion import ingest_document
from app.rag.pipeline import hybrid_retrieve
from app.schemas.tools import DocumentSearchInput

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    settings = get_settings()
    raw_bytes = await file.read()
    try:
        clean_name = validate_upload_filename(file.filename or "upload.txt", len(raw_bytes))
    except SecurityViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = (settings.upload_dir / clean_name).resolve()
    target_path.write_bytes(raw_bytes)

    ingest_info = ingest_document(file_path=target_path)
    doc_row = await repo.save_uploaded_document(
        db,
        user_id=user.id,
        filename=clean_name,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw_bytes),
        chunk_count=ingest_info["chunk_count"],
        storage_path=str(target_path),
    )
    return {
        "id": doc_row.id,
        "filename": doc_row.filename,
        "chunk_count": doc_row.chunk_count,
        "page_count": ingest_info["page_count"],
        "status": doc_row.status,
    }


@router.get("")
async def list_documents(db: AsyncSession = Depends(get_db)) -> dict:
    docs = await repo.list_uploaded_documents(db)
    return {
        "documents": [
            {
                "id": d.id,
                "filename": d.filename,
                "size_bytes": d.size_bytes,
                "chunk_count": d.chunk_count,
                "status": d.status,
                "created_at": d.created_at,
            }
            for d in docs
        ]
    }


@router.post("/search")
async def search_documents(body: DocumentSearchInput) -> dict:
    hits = hybrid_retrieve(
        body.query,
        top_k=body.top_k,
        filename_filter=body.filename_filter,
        use_reranker=body.use_reranker,
    )
    return {"query": body.query, "count": len(hits), "hits": hits}
