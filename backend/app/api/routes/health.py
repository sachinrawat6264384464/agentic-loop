"""Health and system diagnostics endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.llm.factory import get_llm_provider
from app.tools.registry import get_tool_registry

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
async def health_check() -> dict:
    settings = get_settings()
    llm_status = await get_llm_provider().health_check()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "llm": llm_status,
        "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
        "qdrant_mode": settings.qdrant_url or f"embedded:{settings.qdrant_path}",
        "tools_registered": get_tool_registry().list_names(),
        "log_dir": str(settings.log_dir),
    }
