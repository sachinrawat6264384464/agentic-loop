"""Background research execution orchestrator with checkpointing, DB sync, and HITL resume."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.core.config import get_settings
from app.db import repository as repo
from app.db.session import get_session_factory
from app.graph.workflow import build_research_graph
from app.services.event_bus import get_event_bus

_RUNNING_TASKS: dict[str, asyncio.Task[None]] = {}


async def _sync_state_to_db(session_id: str, node_name: str, state_delta: dict[str, Any]) -> None:
    factory = get_session_factory()
    async with factory() as db:
        iteration = int(state_delta.get("iteration_count", 0))
        if "goal_analysis" in state_delta:
            await repo.persist_goal_analysis(db, session_id, state_delta["goal_analysis"])
        if "task_plan" in state_delta:
            await repo.sync_tasks(db, session_id, state_delta["task_plan"])
        if "evaluation" in state_delta and state_delta["evaluation"]:
            decision_action = (state_delta.get("decision") or {}).get("action", "")
            await repo.record_evaluation(
                db,
                session_id=session_id,
                iteration=iteration,
                evaluation=state_delta["evaluation"],
                decision=decision_action,
            )
        if "decision" in state_delta and state_delta["decision"]:
            # Update latest evaluation decision if needed
            pass
        if "final_report" in state_delta and state_delta["final_report"]:
            await repo.persist_sources_and_report(
                db,
                session_id=session_id,
                sources=state_delta.get("retrieved_documents", []),
                citations=state_delta.get("citations", []),
                report_markdown=state_delta["final_report"],
                report_format=state_delta.get("output_format", "markdown"),
                verification_summary=state_delta.get("verification_report") or {},
            )
        await repo.record_checkpoint_ref(
            db,
            session_id=session_id,
            thread_id=session_id,
            node_name=node_name,
            iteration=iteration,
        )


async def execute_research_session(
    session_id: str,
    *,
    initial_state: dict[str, Any] | None = None,
    resume_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run or resume a research session through LangGraph with AsyncSqliteSaver checkpointing."""
    settings = get_settings()
    bus = get_event_bus()
    factory = get_session_factory()
    settings.checkpoint_db_path.parent.mkdir(parents=True, exist_ok=True)

    async with factory() as db:
        await repo.update_session_status(db, session_id, status="running", clear_hitl=True)

    await bus.emit(
        session_id=session_id,
        event_type="workflow_started" if resume_payload is None else "workflow_resumed",
        agent="orchestrator",
        iteration=0,
        message="Starting LangGraph research execution." if resume_payload is None else "Resuming research from checkpoint.",
    )

    config = {"configurable": {"thread_id": session_id}, "recursion_limit": 80}
    graph_input: Any = Command(resume=resume_payload) if resume_payload is not None else initial_state

    latest_state: dict[str, Any] = dict(initial_state or {})
    try:
        async with AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_db_path)) as checkpointer:
            compiled = build_research_graph(checkpointer=checkpointer)
            async for chunk in compiled.astream(graph_input, config=config, stream_mode="updates"):
                for node_name, delta in chunk.items():
                    if node_name == "__interrupt__":
                        interrupt_obj = delta[0] if isinstance(delta, (list, tuple)) and delta else delta
                        payload = getattr(interrupt_obj, "value", interrupt_obj)
                        async with factory() as db:
                            await repo.update_session_status(
                                db,
                                session_id,
                                status="paused_hitl",
                                iteration_count=latest_state.get("iteration_count"),
                                tool_call_count=latest_state.get("tool_call_count"),
                                pending_hitl_payload=payload if isinstance(payload, dict) else {"raw": str(payload)},
                            )
                        return latest_state

                    if isinstance(delta, dict):
                        latest_state.update(delta)
                        await _sync_state_to_db(session_id, node_name, latest_state)
                        async with factory() as db:
                            await repo.update_session_status(
                                db,
                                session_id,
                                status="running",
                                iteration_count=latest_state.get("iteration_count", 0),
                                tool_call_count=latest_state.get("tool_call_count", 0),
                            )

        async with factory() as db:
            await repo.update_session_status(
                db,
                session_id,
                status="completed",
                iteration_count=latest_state.get("iteration_count", 0),
                tool_call_count=latest_state.get("tool_call_count", 0),
                clear_hitl=True,
            )
        return latest_state

    except Exception as exc:
        await bus.emit(
            session_id=session_id,
            event_type="workflow_failed",
            agent="orchestrator",
            iteration=latest_state.get("iteration_count", 0),
            status="error",
            message=f"Workflow failed: {exc}",
            data={"error": str(exc)},
        )
        async with factory() as db:
            await repo.update_session_status(
                db,
                session_id,
                status="failed",
                iteration_count=latest_state.get("iteration_count", 0),
                tool_call_count=latest_state.get("tool_call_count", 0),
                error_message=str(exc),
            )
        raise


def start_background_research(
    session_id: str,
    *,
    initial_state: dict[str, Any] | None = None,
    resume_payload: dict[str, Any] | None = None,
) -> asyncio.Task[None]:
    async def _runner() -> None:
        try:
            await execute_research_session(
                session_id,
                initial_state=initial_state,
                resume_payload=resume_payload,
            )
        except Exception:
            # Error already persisted and logged in execute_research_session
            pass
        finally:
            _RUNNING_TASKS.pop(session_id, None)

    task = asyncio.create_task(_runner())
    _RUNNING_TASKS[session_id] = task
    return task


def build_initial_state(
    *,
    session_id: str,
    user_id: str,
    raw_goal: str,
    instructions: str = "",
    output_format: str = "markdown",
    runtime_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "user_id": user_id,
        "raw_goal": raw_goal,
        "instructions": instructions,
        "output_format": output_format,
        "task_plan": [],
        "completed_tasks": [],
        "pending_tasks": [],
        "tool_calls": [],
        "observations": [],
        "retrieved_documents": [],
        "evidence": [],
        "iteration_count": 0,
        "tool_call_count": 0,
        "replan_count": 0,
        "started_at_epoch": time.time(),
        "execution_status": "starting",
        "citations": [],
        "errors": [],
        "runtime_config": runtime_config or {},
    }
