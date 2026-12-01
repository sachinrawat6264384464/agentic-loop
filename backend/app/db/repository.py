"""Database repository helpers for sessions, tasks, execution logs, and reports."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import hash_password
from app.db.models import (
    AgentExecution,
    Citation,
    EvaluationRecord,
    Observation,
    ResearchGoal,
    ResearchReport,
    ResearchSession,
    ResearchSource,
    ResearchTask,
    ToolExecution,
    UploadedDocument,
    User,
    WorkflowCheckpointRef,
)


async def ensure_default_user(db: AsyncSession) -> User:
    """Create or fetch the local default user for zero-friction local runs."""
    stmt = select(User).where(User.email == "local@research.agent")
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if user is None:
        user = User(
            email="local@research.agent",
            hashed_password=hash_password("local-dev-password"),
            role="admin",
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    return user


async def create_research_session(
    db: AsyncSession,
    *,
    user_id: str,
    raw_prompt: str,
    instructions: str = "",
    output_format: str = "markdown",
    config_snapshot: dict[str, Any] | None = None,
) -> ResearchSession:
    title = raw_prompt.strip().splitlines()[0][:160] or "Untitled Research"
    session = ResearchSession(
        user_id=user_id,
        title=title,
        status="pending",
        config_snapshot=config_snapshot or {},
    )
    db.add(session)
    await db.flush()

    goal = ResearchGoal(
        session_id=session.id,
        raw_prompt=raw_prompt,
        instructions=instructions,
        expected_output=output_format,
    )
    db.add(goal)
    await db.commit()
    await db.refresh(session)
    return session


async def get_session_detail(db: AsyncSession, session_id: str) -> ResearchSession | None:
    stmt = (
        select(ResearchSession)
        .where(ResearchSession.id == session_id)
        .options(
            selectinload(ResearchSession.goal),
            selectinload(ResearchSession.tasks),
            selectinload(ResearchSession.evaluations),
            selectinload(ResearchSession.sources),
            selectinload(ResearchSession.citations),
            selectinload(ResearchSession.report),
            selectinload(ResearchSession.observations),
            selectinload(ResearchSession.tool_executions),
            selectinload(ResearchSession.agent_executions),
        )
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def list_sessions(db: AsyncSession, limit: int = 50) -> list[ResearchSession]:
    stmt = select(ResearchSession).order_by(desc(ResearchSession.created_at)).limit(limit)
    res = await db.execute(stmt)
    return list(res.scalars().all())


async def update_session_status(
    db: AsyncSession,
    session_id: str,
    *,
    status: str,
    iteration_count: int | None = None,
    tool_call_count: int | None = None,
    pending_hitl_payload: dict[str, Any] | None = None,
    clear_hitl: bool = False,
    error_message: str | None = None,
) -> None:
    stmt = select(ResearchSession).where(ResearchSession.id == session_id)
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()
    if session is None:
        return
    session.status = status
    session.updated_at = datetime.now(timezone.utc)
    if iteration_count is not None:
        session.iteration_count = iteration_count
    if tool_call_count is not None:
        session.tool_call_count = tool_call_count
    if clear_hitl:
        session.pending_hitl_payload = None
    elif pending_hitl_payload is not None:
        session.pending_hitl_payload = pending_hitl_payload
    if error_message is not None:
        session.error_message = error_message
    await db.commit()


async def persist_goal_analysis(db: AsyncSession, session_id: str, analysis: dict[str, Any]) -> None:
    stmt = select(ResearchGoal).where(ResearchGoal.session_id == session_id)
    res = await db.execute(stmt)
    goal = res.scalar_one_or_none()
    if goal is None:
        return
    goal.primary_goal = analysis.get("goal", "")
    goal.topic = analysis.get("topic", "")
    goal.requirements = analysis.get("requirements", [])
    goal.constraints = analysis.get("constraints", [])
    goal.expected_output = analysis.get("expected_output", goal.expected_output)
    goal.success_criteria = analysis.get("success_criteria", [])
    await db.commit()


async def sync_tasks(db: AsyncSession, session_id: str, tasks: list[dict[str, Any]]) -> None:
    stmt = select(ResearchTask).where(ResearchTask.session_id == session_id)
    res = await db.execute(stmt)
    existing = {t.task_key: t for t in res.scalars().all()}
    for t in tasks:
        key = t["task_id"]
        if key in existing:
            row = existing[key]
            row.title = t.get("title", row.title)
            row.description = t.get("description", row.description)
            row.assigned_tool = t.get("assigned_tool", row.assigned_tool)
            row.priority = int(t.get("priority", row.priority))
            row.status = t.get("status", row.status)
            row.retry_count = int(t.get("retry_count", row.retry_count))
        else:
            db.add(
                ResearchTask(
                    session_id=session_id,
                    task_key=key,
                    title=t.get("title", ""),
                    description=t.get("description", ""),
                    assigned_tool=t.get("assigned_tool", "web_search"),
                    priority=int(t.get("priority", 1)),
                    status=t.get("status", "pending"),
                    retry_count=int(t.get("retry_count", 0)),
                )
            )
    await db.commit()


async def record_agent_execution(
    db: AsyncSession,
    *,
    session_id: str,
    iteration: int,
    agent_name: str,
    status: str,
    duration_ms: int,
    input_summary: dict[str, Any] | None = None,
    output_summary: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> None:
    db.add(
        AgentExecution(
            session_id=session_id,
            iteration=iteration,
            agent_name=agent_name,
            status=status,
            duration_ms=duration_ms,
            input_summary=input_summary or {},
            output_summary=output_summary or {},
            error_message=error_message,
        )
    )
    await db.commit()


async def record_tool_execution(
    db: AsyncSession,
    *,
    session_id: str,
    task_key: str,
    iteration: int,
    tool_name: str,
    arguments: dict[str, Any],
    status: str,
    duration_ms: int,
    error_message: str | None = None,
) -> None:
    db.add(
        ToolExecution(
            session_id=session_id,
            task_key=task_key,
            iteration=iteration,
            tool_name=tool_name,
            arguments=arguments,
            status=status,
            duration_ms=duration_ms,
            error_message=error_message,
        )
    )
    await db.commit()


async def record_observation(
    db: AsyncSession,
    *,
    session_id: str,
    task_key: str,
    tool_name: str,
    summary: str,
    extracted_facts: list[str],
    source_urls: list[str],
) -> None:
    db.add(
        Observation(
            session_id=session_id,
            task_key=task_key,
            tool_name=tool_name,
            summary=summary,
            extracted_facts=extracted_facts,
            source_urls=source_urls,
        )
    )
    await db.commit()


async def record_evaluation(
    db: AsyncSession,
    *,
    session_id: str,
    iteration: int,
    evaluation: dict[str, Any],
    decision: str,
) -> None:
    db.add(
        EvaluationRecord(
            session_id=session_id,
            iteration=iteration,
            goal_complete=bool(evaluation.get("goal_complete", False)),
            coverage_score=float(evaluation.get("coverage_score", 0.0)),
            relevance_score=float(evaluation.get("relevance_score", 0.0)),
            source_quality_score=float(evaluation.get("source_quality_score", 0.0)),
            evidence_score=float(evaluation.get("evidence_score", 0.0)),
            missing_requirements=evaluation.get("missing_requirements", []),
            decision=decision,
            reason=evaluation.get("reason", ""),
        )
    )
    await db.commit()


async def persist_sources_and_report(
    db: AsyncSession,
    *,
    session_id: str,
    sources: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    report_markdown: str,
    report_format: str,
    verification_summary: dict[str, Any],
) -> None:
    for src in sources:
        db.add(
            ResearchSource(
                session_id=session_id,
                source_type=src.get("source_type", "web_search"),
                title=src.get("title", "")[:500],
                url=src.get("url", ""),
                snippet=src.get("snippet", ""),
                metadata_json=src.get("metadata", {}),
            )
        )
    for cit in citations:
        db.add(
            Citation(
                session_id=session_id,
                claim_text=cit.get("claim", ""),
                source_url=cit.get("source_url") or "",
                source_title=cit.get("source_title") or "",
                verified=bool(cit.get("verified", False)),
                confidence=float(cit.get("confidence", 0.0)),
                verification_note=cit.get("note", ""),
            )
        )

    stmt = select(ResearchReport).where(ResearchReport.session_id == session_id)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is None:
        db.add(
            ResearchReport(
                session_id=session_id,
                format=report_format,
                markdown_content=report_markdown,
                citations_json=citations,
                verification_summary=verification_summary,
            )
        )
    else:
        existing.markdown_content = report_markdown
        existing.citations_json = citations
        existing.verification_summary = verification_summary

    await db.commit()


async def record_checkpoint_ref(
    db: AsyncSession, *, session_id: str, thread_id: str, node_name: str, iteration: int
) -> None:
    db.add(
        WorkflowCheckpointRef(
            session_id=session_id,
            thread_id=thread_id,
            node_name=node_name,
            iteration=iteration,
        )
    )
    await db.commit()


async def save_uploaded_document(
    db: AsyncSession,
    *,
    user_id: str,
    filename: str,
    mime_type: str,
    size_bytes: int,
    chunk_count: int,
    storage_path: str,
) -> UploadedDocument:
    doc = UploadedDocument(
        user_id=user_id,
        filename=filename,
        mime_type=mime_type,
        size_bytes=size_bytes,
        chunk_count=chunk_count,
        storage_path=storage_path,
        status="indexed",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


async def list_uploaded_documents(db: AsyncSession) -> list[UploadedDocument]:
    stmt = select(UploadedDocument).order_by(desc(UploadedDocument.created_at))
    res = await db.execute(stmt)
    return list(res.scalars().all())
