"""Shared pytest fixtures for isolated DB, Qdrant, logs, and FastAPI test client."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_research.db"
    ckpt_file = tmp_path / "test_checkpoints.db"
    log_dir = tmp_path / "logs"
    qdrant_dir = tmp_path / "qdrant"
    upload_dir = tmp_path / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("LOG_DIR", str(log_dir))
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("SYNC_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("CHECKPOINT_DB_PATH", str(ckpt_file))
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_PATH", str(qdrant_dir))
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("USE_RERANKER", "false")
    monkeypatch.setenv("MAX_RETRIES_PER_TOOL", "1")
    monkeypatch.setenv("ENABLE_HITL", "false")

    from app.core.config import get_settings
    from app.db import session as db_session
    from app.rag import bm25, embeddings, reranker, vector_store

    get_settings.cache_clear()
    embeddings.get_embedding_service.cache_clear()
    vector_store.get_vector_store.cache_clear()
    bm25.get_bm25_index.cache_clear()
    reranker.get_reranker.cache_clear()
    db_session._engine = None
    db_session._session_factory = None
    yield
    if db_session._engine is not None:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if not loop.is_closed():
                loop.run_until_complete(db_session.dispose_engine())
        except Exception:
            pass
    get_settings.cache_clear()
