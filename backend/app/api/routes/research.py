"""Research session lifecycle, live SSE streaming, HITL resume, and report download."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.logging import read_session_trace
from app.db import repository as repo
from app.db.models import User
from app.db.session import get_db
from app.schemas.research import HITLDecisionRequest, ResearchCreateRequest
from app.services.event_bus import get_event_bus
from app.services.research_runner import build_initial_state, start_background_research

router = APIRouter(prefix="/api/research", tags=["research"])


@router.post("")
async def start_research(
    body: ResearchCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    settings = get_settings()
    runtime_cfg = {
        "max_iterations": body.max_iterations or settings.max_iterations,
        "max_tool_calls": body.max_tool_calls or settings.max_tool_calls,
        "enable_hitl": settings.enable_hitl if body.enable_hitl is None else body.enable_hitl,
        "use_rag": body.use_rag,
        "use_web": body.use_web,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.ollama_model if settings.llm_provider == "ollama" else settings.openai_model,
    }
    session = await repo.create_research_session(
        db,
        user_id=user.id,
        raw_prompt=body.goal,
        instructions=body.instructions,
        output_format=body.output_format,
        config_snapshot=runtime_cfg,
    )
    initial_state = build_initial_state(
        session_id=session.id,
        user_id=user.id,
        raw_goal=body.goal,
        instructions=body.instructions,
        output_format=body.output_format,
        runtime_config=runtime_cfg,
    )
    start_background_research(session.id, initial_state=initial_state)
    return {
        "session_id": session.id,
        "status": "running",
        "stream_url": f"/api/research/{session.id}/stream",
        "trace_url": f"/api/logs/sessions/{session.id}",
    }


@router.get("")
async def get_sessions(db: AsyncSession = Depends(get_db)) -> dict:
    sessions = await repo.list_sessions(db, limit=100)
    summary = {
        "total": len(sessions),
        "completed": sum(1 for s in sessions if s.status == "completed"),
        "running": sum(1 for s in sessions if s.status in {"running", "pending"}),
        "paused_hitl": sum(1 for s in sessions if s.status == "paused_hitl"),
        "failed": sum(1 for s in sessions if s.status == "failed"),
    }
    items = [
        {
            "id": s.id,
            "title": s.title,
            "status": s.status,
            "iteration_count": s.iteration_count,
            "tool_call_count": s.tool_call_count,
            "created_at": s.created_at,
            "updated_at": s.updated_at,
        }
        for s in sessions
    ]
    return {"summary": summary, "sessions": items}


@router.get("/{session_id}")
async def get_session(session_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    s = await repo.get_session_detail(db, session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Research session not found.")
    return {
        "id": s.id,
        "title": s.title,
        "status": s.status,
        "iteration_count": s.iteration_count,
        "tool_call_count": s.tool_call_count,
        "error_message": s.error_message,
        "pending_hitl": s.pending_hitl_payload,
        "goal": {
            "raw_prompt": s.goal.raw_prompt,
            "primary_goal": s.goal.primary_goal,
            "topic": s.goal.topic,
            "requirements": s.goal.requirements,
            "constraints": s.goal.constraints,
            "expected_output": s.goal.expected_output,
        }
        if s.goal
        else None,
        "tasks": [
            {
                "task_key": t.task_key,
                "title": t.title,
                "description": t.description,
                "assigned_tool": t.assigned_tool,
                "priority": t.priority,
                "status": t.status,
                "retry_count": t.retry_count,
            }
            for t in s.tasks
        ],
        "evaluations": [
            {
                "iteration": e.iteration,
                "goal_complete": e.goal_complete,
                "coverage_score": e.coverage_score,
                "relevance_score": e.relevance_score,
                "source_quality_score": e.source_quality_score,
                "evidence_score": e.evidence_score,
                "missing_requirements": e.missing_requirements,
                "decision": e.decision,
                "reason": e.reason,
                "created_at": e.created_at,
            }
            for e in sorted(s.evaluations, key=lambda x: (x.iteration, x.created_at))
        ],
        "tool_executions": [
            {
                "task_key": te.task_key,
                "iteration": te.iteration,
                "tool_name": te.tool_name,
                "arguments": te.arguments,
                "status": te.status,
                "duration_ms": te.duration_ms,
                "error_message": te.error_message,
                "created_at": te.created_at,
            }
            for te in sorted(s.tool_executions, key=lambda x: (x.iteration, x.created_at))
        ],
        "observations": [
            {
                "task_key": ob.task_key,
                "tool_name": ob.tool_name,
                "summary": ob.summary,
                "extracted_facts": ob.extracted_facts,
                "source_urls": ob.source_urls,
                "created_at": ob.created_at,
            }
            for ob in sorted(s.observations, key=lambda x: x.created_at)
        ],
        "agent_executions": [
            {
                "iteration": ae.iteration,
                "agent_name": ae.agent_name,
                "status": ae.status,
                "duration_ms": ae.duration_ms,
                "input_summary": ae.input_summary,
                "output_summary": ae.output_summary,
                "created_at": ae.created_at,
            }
            for ae in sorted(s.agent_executions, key=lambda x: (x.iteration, x.created_at))
        ],
        "sources": [
            {
                "source_type": src.source_type,
                "title": src.title,
                "url": src.url,
                "snippet": src.snippet,
            }
            for src in s.sources
        ],
        "citations": [
            {
                "claim": c.claim_text,
                "source_url": c.source_url,
                "source_title": c.source_title,
                "verified": c.verified,
                "confidence": c.confidence,
                "note": c.verification_note,
            }
            for c in s.citations
        ],
        "report": {
            "format": s.report.format,
            "markdown_content": s.report.markdown_content,
            "verification_summary": s.report.verification_summary,
        }
        if s.report
        else None,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
    }


@router.get("/{session_id}/stream")
async def stream_session_events(session_id: str) -> EventSourceResponse:
    bus = get_event_bus()
    queue = bus.subscribe(session_id)

    async def event_generator():
        try:
            # Replay historical events first
            existing = read_session_trace(session_id)
            for ev in existing:
                yield {"event": "trace", "data": json.dumps(ev, default=str)}
                if ev.get("event_type") in {"workflow_completed", "workflow_failed"}:
                    return

            while True:
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield {"event": "trace", "data": json.dumps(ev, default=str)}
                    if ev.get("event_type") in {"workflow_completed", "workflow_failed"}:
                        return
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
        finally:
            bus.unsubscribe(session_id, queue)

    return EventSourceResponse(event_generator())


@router.post("/{session_id}/hitl")
async def submit_hitl_decision(
    session_id: str,
    body: HITLDecisionRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    s = await repo.get_session_detail(db, session_id)
    if s is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if s.status != "paused_hitl":
        raise HTTPException(status_code=400, detail=f"Session is not paused for HITL (status={s.status}).")

    start_background_research(
        session_id,
        resume_payload=body.model_dump(),
    )
    return {"session_id": session_id, "status": "resuming", "decision": body.decision}


@router.get("/{session_id}/report/download")
async def download_report(session_id: str, db: AsyncSession = Depends(get_db)) -> Response:
    s = await repo.get_session_detail(db, session_id)
    if s is None or s.report is None:
        raise HTTPException(status_code=404, detail="Report not available yet.")
    return Response(
        content=s.report.markdown_content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="research_{session_id[:8]}.md"'},
    )
