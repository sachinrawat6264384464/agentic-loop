"""Evaluation & Reflection Agent: assesses coverage, quality, and missing gaps."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.llm.factory import get_llm_provider
from app.prompts.evaluation_prompt import EVALUATION_SYSTEM_PROMPT
from app.schemas.agent import EvaluationResult
from app.services.event_bus import get_event_bus


async def evaluation_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()
    cfg = state.get("runtime_config", {})

    llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
    pending = [t for t in state.get("task_plan", []) if t.get("status") == "pending"]
    completed = [t for t in state.get("task_plan", []) if t.get("status") == "completed"]
    obs_summaries = [
        f"[{o.get('task_id')}] ({'ok' if o.get('success') else 'fail'}): {o.get('summary')}"
        for o in state.get("observations", [])
    ]

    user_prompt = (
        f"Iteration: {iteration}\n"
        f"Goal: {state['raw_goal']}\n"
        f"Requirements: {state.get('requirements', [])}\n"
        f"Completed tasks: {len(completed)} -> {[t['title'] for t in completed]}\n"
        f"Pending tasks: {len(pending)} -> {[t['title'] for t in pending]}\n"
        f"Collected Evidence Items: {len(state.get('evidence', []))}\n"
        f"Unique Retrieved Sources: {len(state.get('retrieved_documents', []))}\n"
        f"Observations:\n" + "\n".join(obs_summaries)
    )

    try:
        eval_res = await llm.generate_structured(
            system_prompt=EVALUATION_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=EvaluationResult,
        )
    except Exception as exc:
        eval_res = EvaluationResult(
            goal_complete=False,
            coverage_score=50.0,
            relevance_score=60.0,
            source_quality_score=60.0,
            evidence_score=50.0,
            missing_requirements=[] if len(pending) > 0 else ["Additional evidence verification"],
            next_action="continue_next_task" if pending else "replan",
            reason=f"Fallback evaluation after schema parse error ({exc}).",
        )
    eval_dict = eval_res.model_dump()

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="evaluation",
        agent="evaluation_reflection",
        iteration=iteration,
        duration_ms=duration_ms,
        message=(
            f"Coverage={eval_res.coverage_score}%, Evidence={eval_res.evidence_score}%, "
            f"Complete={eval_res.goal_complete}"
        ),
        data=eval_dict,
    )

    return {"evaluation": eval_dict}
