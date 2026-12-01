"""Tool Selection & Routing Agent: LLM-assisted tool routing bounded by permissions."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.llm.factory import get_llm_provider
from app.prompts.tool_selector_prompt import TOOL_SELECTOR_SYSTEM_PROMPT
from app.schemas.agent import ToolSelection
from app.services.event_bus import get_event_bus
from app.tools.registry import get_tool_registry


def _permitted_tools(cfg: dict[str, Any], registry: Any) -> list[str]:
    use_web = cfg.get("use_web", True)
    use_rag = cfg.get("use_rag", True)
    allowed: list[str] = []
    for name in registry.list_names():
        if name in {"citation_verification", "report_generation", "reranker"}:
            continue
        if not use_web and name in {"web_search", "web_fetch"}:
            continue
        if not use_rag and name in {"hybrid_search", "vector_search", "bm25_search", "document_search", "pdf_reader"}:
            continue
        allowed.append(name)
    return allowed or ["hybrid_search"]


def _normalize_args(tool_name: str, raw_args: dict[str, Any], fallback_query: str) -> dict[str, Any]:
    query = str(raw_args.get("query") or raw_args.get("url") or raw_args.get("file_path") or fallback_query)
    if tool_name == "web_fetch":
        return {"url": str(raw_args.get("url") or query)}
    if tool_name == "pdf_reader":
        return {"file_path": str(raw_args.get("file_path") or query)}
    if tool_name in {"hybrid_search", "vector_search", "bm25_search", "document_search"}:
        return {"query": query, "top_k": int(raw_args.get("top_k") or 5)}
    return {"query": query, "max_results": int(raw_args.get("max_results") or 5)}


async def tool_selection_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 0) + 1
    bus = get_event_bus()
    registry = get_tool_registry()
    cfg = state.get("runtime_config", {})

    decision = state.get("decision") or {}
    decision_action = decision.get("action", "")

    pending = [t for t in state.get("task_plan", []) if t.get("status") == "pending"]
    if not pending and decision_action == "search_additional_evidence":
        # Synthesize an ad-hoc evidence-gathering task from decision feedback
        missing = (state.get("evaluation") or {}).get("missing_requirements", [])
        target = missing[0] if missing else state["raw_goal"]
        current_task = {
            "task_id": f"extra_evidence_{iteration}",
            "title": f"Gather additional evidence: {target[:80]}",
            "description": decision.get("reason", "Collect stronger supporting evidence"),
            "assigned_tool": "web_search" if cfg.get("use_web", True) else "hybrid_search",
            "priority": 1,
            "dependencies": [],
            "status": "pending",
            "retry_count": 0,
            "query_hint": decision.get("rewritten_query") or f"{state['raw_goal'][:100]} {target}".strip(),
        }
    elif not pending:
        await bus.emit(
            session_id=session_id,
            event_type="tool_selection_skipped",
            agent="tool_selection",
            iteration=iteration,
            message="No pending tasks left to select a tool for.",
        )
        return {
            "iteration_count": iteration,
            "current_task": None,
            "selected_tool": None,
        }
    else:
        completed_ids = {t["task_id"] for t in state.get("completed_tasks", [])}
        ready = [
            t for t in sorted(pending, key=lambda x: x.get("priority", 5))
            if all(dep in completed_ids for dep in t.get("dependencies", []))
        ]
        current_task = ready[0] if ready else pending[0]

    permitted = _permitted_tools(cfg, registry)
    suggested_tool = current_task.get("assigned_tool", permitted[0])
    if decision_action == "reassign_tool" and decision.get("reassigned_tool") in permitted:
        suggested_tool = str(decision["reassigned_tool"])
    elif suggested_tool not in permitted:
        suggested_tool = permitted[0]

    rewritten_query = (
        decision.get("rewritten_query")
        if decision_action in {"retry_or_rewrite", "search_additional_evidence", "reassign_tool"}
        else None
    )
    query_hint = str(rewritten_query or current_task.get("query_hint") or current_task.get("title") or state["raw_goal"])

    llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
    recent_calls = state.get("tool_calls", [])[-3:]
    user_prompt = (
        f"Task ID: {current_task['task_id']}\n"
        f"Task Title: {current_task['title']}\n"
        f"Task Description: {current_task.get('description', '')}\n"
        f"Suggested Tool: {suggested_tool}\n"
        f"Query Hint: {query_hint}\n"
        f"Permitted Tools: {permitted}\n"
        f"Previous Decision Action: {decision_action or 'initial'}\n"
        f"Recent Tool Calls: {recent_calls}"
    )

    try:
        selection = await llm.generate_structured(
            system_prompt=TOOL_SELECTOR_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=ToolSelection,
        )
    except Exception:
        # Programmatic fallback if LLM produces malformed tool selection
        selection = ToolSelection(
            task_id=current_task["task_id"],
            tool_name=suggested_tool,
            arguments=_normalize_args(suggested_tool, {}, query_hint),
            rationale=f"Fallback selection of permitted tool '{suggested_tool}'.",
        )

    # Enforce permission & argument normalization programmatically
    chosen_tool = selection.tool_name if selection.tool_name in permitted else suggested_tool
    if decision_action == "reassign_tool" and decision.get("reassigned_tool") in permitted:
        chosen_tool = str(decision["reassigned_tool"])

    normalized_args = _normalize_args(chosen_tool, selection.arguments, query_hint)
    requires_hitl = bool(cfg.get("enable_hitl", False) and chosen_tool == "web_fetch")

    final_selection = ToolSelection(
        task_id=current_task["task_id"],
        tool_name=chosen_tool,
        arguments=normalized_args,
        rationale=selection.rationale or f"Selected '{chosen_tool}' for '{current_task['title']}'.",
        requires_hitl=requires_hitl,
        hitl_reason="External web page fetch approval requested by HITL policy." if requires_hitl else "",
    )

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="tool_selected",
        agent="tool_selection",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Selected tool '{chosen_tool}' for task '{current_task['title']}'.",
        data=final_selection.model_dump(),
    )

    return {
        "iteration_count": iteration,
        "current_task": current_task,
        "selected_tool": final_selection.model_dump(),
    }
