"""Runtime configuration inspection and updates."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.research import SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
async def get_runtime_settings() -> dict:
    s = get_settings()
    return {
        "llm_provider": s.llm_provider,
        "ollama_base_url": s.ollama_base_url,
        "ollama_model": s.ollama_model,
        "openai_model": s.openai_model,
        "max_iterations": s.max_iterations,
        "max_tool_calls": s.max_tool_calls,
        "max_retries_per_tool": s.max_retries_per_tool,
        "tool_timeout_seconds": s.tool_timeout_seconds,
        "execution_deadline_seconds": s.execution_deadline_seconds,
        "enable_hitl": s.enable_hitl,
        "use_reranker": s.use_reranker,
        "embedding_model": s.embedding_model,
        "reranker_model": s.reranker_model,
    }


@router.patch("")
async def update_runtime_settings(body: SettingsUpdateRequest) -> dict:
    s = get_settings()
    if body.llm_provider is not None:
        s.llm_provider = body.llm_provider
    if body.ollama_model is not None:
        s.ollama_model = body.ollama_model
    if body.openai_model is not None:
        s.openai_model = body.openai_model
    if body.max_iterations is not None:
        s.max_iterations = body.max_iterations
    if body.max_tool_calls is not None:
        s.max_tool_calls = body.max_tool_calls
    if body.enable_hitl is not None:
        s.enable_hitl = body.enable_hitl
    if body.use_reranker is not None:
        s.use_reranker = body.use_reranker
    return await get_runtime_settings()
