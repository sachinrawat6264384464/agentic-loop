"""Log inspection & manual trace verification endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.core.logging import audit_session_trace, read_session_trace

router = APIRouter(prefix="/api/logs", tags=["logs"])


@router.get("/sessions")
async def list_trace_logs() -> dict:
    settings = get_settings()
    exec_dir = settings.log_dir / "executions"
    exec_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(exec_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    summaries = []
    for f in files[:50]:
        sid = f.stem
        events = read_session_trace(sid)
        audit = audit_session_trace(events)
        summaries.append(
            {
                "session_id": sid,
                "log_file": str(f),
                "size_bytes": f.stat().st_size,
                "healthy": audit.get("healthy"),
                "completed": audit.get("completed"),
                "total_events": audit.get("total_events"),
                "error_count": audit.get("error_count"),
            }
        )
    return {"sessions": summaries}


@router.get("/sessions/{session_id}")
async def inspect_session_logs(session_id: str) -> dict:
    events = read_session_trace(session_id)
    audit = audit_session_trace(events)
    return {
        "session_id": session_id,
        "audit": audit,
        "events": events,
    }


@router.get("/sessions/{session_id}/summary")
async def inspect_session_summary(session_id: str) -> dict:
    events = read_session_trace(session_id)
    audit = audit_session_trace(events)
    return {
        "session_id": session_id,
        "audit": audit,
    }


@router.get("/system")
async def tail_system_logs(lines: int = 100) -> dict:
    settings = get_settings()
    sys_log = settings.log_dir / "system.log"
    if not sys_log.exists():
        return {"lines": [], "path": str(sys_log)}
    content = sys_log.read_text(encoding="utf-8", errors="ignore").splitlines()
    return {"path": str(sys_log), "lines": content[-max(1, min(lines, 500)) :]}
