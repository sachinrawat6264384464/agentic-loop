"""Planning Agent: decomposes goal into prioritized tasks and replans on missing evidence."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.llm.factory import get_llm_provider
from app.prompts.planner_prompt import PLANNER_SYSTEM_PROMPT
from app.schemas.agent import TaskPlan
from app.services.event_bus import get_event_bus


async def planning_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 0)
    bus = get_event_bus()
    cfg = state.get("runtime_config", {})

    existing_plan = list(state.get("task_plan", []))
    evaluation = state.get("evaluation") or {}
    missing = evaluation.get("missing_requirements", [])
    feedback = state.get("feedback", "")
    is_replan = bool(existing_plan)

    await bus.emit(
        session_id=session_id,
        event_type="agent_started",
        agent="planning",
        iteration=iteration,
        message="Re-planning tasks for missing requirements." if is_replan else "Creating initial research task plan.",
        data={"is_replan": is_replan, "missing_requirements": missing},
    )

    llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
    goal_analysis = state.get("goal_analysis", {})
    use_web = cfg.get("use_web", True)
    use_rag = cfg.get("use_rag", True)

    mode_label = "REPLAN" if is_replan else "INITIAL_PLAN"
    user_prompt = (
        f"Mode: {mode_label}\n"
        f"Goal: {goal_analysis.get('goal', state['raw_goal'])}\n"
        f"Requirements: {state.get('requirements', [])}\n"
        f"Constraints: {state.get('constraints', [])}\n"
        f"Use Web Tools: {use_web} | Use RAG Tools: {use_rag}\n"
        f"Existing completed tasks: {[t['title'] for t in state.get('completed_tasks', [])]}\n"
        f"Missing Requirements: {missing}\n"
        f"Feedback / HITL Note: {feedback or state.get('hitl_note', '')}"
    )

    plan = await llm.generate_structured(
        system_prompt=PLANNER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=TaskPlan,
    )

    new_tasks = [t.model_dump() for t in plan.tasks]
    seen_ids = {t.get("task_id") for t in existing_plan}
    # Enforce tool permissions and guarantee unique task IDs
    for idx, t in enumerate(new_tasks, start=1):
        if is_replan:
            t["task_id"] = f"replan_{state.get('replan_count', 0) + 1}_{idx}"
        elif not t.get("task_id") or t["task_id"] in seen_ids:
            t["task_id"] = f"t{idx}"
        seen_ids.add(t["task_id"])
        if not use_web and t["assigned_tool"] in {"web_search", "web_fetch"}:
            t["assigned_tool"] = "hybrid_search"
        if not use_rag and t["assigned_tool"] in {"hybrid_search", "vector_search", "bm25_search", "document_search"}:
            t["assigned_tool"] = "web_search"
        if not t.get("query_hint"):
            t["query_hint"] = f"{goal_analysis.get('topic', state['raw_goal'])} {t['title']}"

    combined_plan = existing_plan + new_tasks if is_replan else new_tasks
    valid_ids = {t["task_id"] for t in combined_plan}
    for t in combined_plan:
        t["dependencies"] = [d for d in t.get("dependencies", []) if d in valid_ids and d != t["task_id"]]
    pending = [t for t in combined_plan if t.get("status") in {"pending", "in_progress"}]

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="plan_updated",
        agent="planning",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Planned {len(new_tasks)} {'follow-up' if is_replan else 'initial'} task(s).",
        data={"strategy": plan.strategy_summary, "tasks": combined_plan},
    )

    return {
        "task_plan": combined_plan,
        "pending_tasks": pending,
        "replan_count": state.get("replan_count", 0) + (1 if is_replan else 0),
        "execution_status": "executing",
    }
