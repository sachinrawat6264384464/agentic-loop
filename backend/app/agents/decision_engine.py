"""Agentic Decision Engine: combines LLM reasoning with non-bypassable programmatic guards."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.core.config import get_settings
from app.llm.factory import get_llm_provider
from app.prompts.decision_prompt import DECISION_SYSTEM_PROMPT
from app.schemas.agent import DecisionOutcome, DecisionProposal
from app.services.event_bus import get_event_bus


async def decision_engine_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()
    settings = get_settings()
    cfg = state.get("runtime_config", {})

    max_iterations = int(cfg.get("max_iterations", settings.max_iterations))
    max_tool_calls = int(cfg.get("max_tool_calls", settings.max_tool_calls))
    deadline_secs = int(cfg.get("execution_deadline_seconds", settings.execution_deadline_seconds))

    elapsed = time.time() - float(state.get("started_at_epoch", time.time()))
    tool_call_count = int(state.get("tool_call_count", 0))
    task_plan = [dict(t) for t in state.get("task_plan", [])]
    pending_tasks = [t for t in task_plan if t.get("status") == "pending"]
    last_out = state.get("last_tool_output") or {}
    evaluation = state.get("evaluation") or {}

    evidence_count = len(state.get("evidence", []))
    source_count = len(state.get("retrieved_documents", []))
    coverage_score = float(evaluation.get("coverage_score", 0.0))
    evidence_score = float(evaluation.get("evidence_score", 0.0))
    missing_reqs = evaluation.get("missing_requirements", [])
    llm_complete = bool(evaluation.get("goal_complete", False))

    checks = {
        "within_iteration_budget": iteration < max_iterations,
        "within_tool_budget": tool_call_count < max_tool_calls,
        "within_time_deadline": elapsed < deadline_secs,
        "no_pending_tasks": len(pending_tasks) == 0,
        "has_min_evidence": evidence_count >= settings.min_evidence_items or source_count >= 2,
        "meets_coverage_threshold": coverage_score >= settings.min_coverage_score,
        "meets_evidence_threshold": evidence_score >= settings.min_evidence_score,
        "no_missing_requirements": len(missing_reqs) == 0,
        "llm_marks_complete": llm_complete,
    }

    current_task = state.get("current_task") or {}
    current_retries = int(current_task.get("retry_count", 0))
    last_success = bool(last_out.get("success", True)) if last_out else True

    # 1. Hard programmatic budget/deadline guard (cannot be overridden by agent)
    if not (checks["within_iteration_budget"] and checks["within_tool_budget"] and checks["within_time_deadline"]):
        outcome = DecisionOutcome(
            action="budget_exhausted_partial",
            reason=(
                f"Execution budget reached (iter={iteration}/{max_iterations}, "
                f"tools={tool_call_count}/{max_tool_calls}, elapsed={elapsed:.1f}s)."
            ),
            programmatic_checks=checks,
        )
    else:
        # 2. Ask Decision Agent (Ollama / LLM) to propose the best next action
        llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
        user_prompt = (
            f"Iteration: {iteration}/{max_iterations}\n"
            f"Goal: {state['raw_goal']}\n"
            f"Current Task: {current_task.get('title', 'None')} (retries={current_retries}, tool={current_task.get('assigned_tool', '')})\n"
            f"Last Tool Success: {last_success}\n"
            f"Last Tool Error: {last_out.get('error')}\n"
            f"Pending Tasks: {len(pending_tasks)} -> {[t.get('title', t.get('task_id', 'task')) for t in pending_tasks]}\n"
            f"Evidence Count: {evidence_count} | Unique Sources: {source_count}\n"
            f"Coverage Score: {coverage_score} | Evidence Score: {evidence_score}\n"
            f"Goal Complete Flag: {llm_complete}\n"
            f"Missing Requirements: {missing_reqs}\n"
            f"Replan Count: {state.get('replan_count', 0)}"
        )
        try:
            proposal = await llm.generate_structured(
                system_prompt=DECISION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema=DecisionProposal,
            )
        except Exception as exc:
            proposal = DecisionProposal(
                action="continue_next_task" if pending_tasks else "replan",
                reason=f"Decision agent fallback after parse error ({exc}).",
            )

        proposed = proposal.action
        override = False
        final_action = proposed
        final_reason = proposal.reason
        rewritten_query = proposal.rewritten_query
        reassigned_tool = proposal.reassigned_tool

        # 3. Programmatic Guardrails & Verification
        # Never allow premature completion on LLM score alone
        if final_action == "verify_and_complete":
            all_gates_pass = (
                checks["no_pending_tasks"]
                and checks["has_min_evidence"]
                and checks["meets_coverage_threshold"]
                and checks["meets_evidence_threshold"]
                and checks["no_missing_requirements"]
                and checks["llm_marks_complete"]
            )
            if not all_gates_pass:
                override = True
                if pending_tasks:
                    final_action = "continue_next_task"
                    final_reason = f"Programmatic override: {len(pending_tasks)} pending task(s) remain."
                elif state.get("replan_count", 0) < 2:
                    final_action = "replan"
                    final_reason = (
                        f"Programmatic override: evidence/coverage gates incomplete "
                        f"(missing={missing_reqs}, coverage={coverage_score}, evidence={evidence_score})."
                    )
                else:
                    final_action = "verify_and_complete"
                    final_reason = "Replan limit reached; proceeding to verify available evidence."

        # Handle tool failure recovery + infinite retry prevention
        if not last_success and current_task:
            if final_action == "retry_or_rewrite" and current_retries > settings.max_retries_per_tool:
                override = True
                alt_tool = "web_search" if current_task.get("assigned_tool") != "web_search" and cfg.get("use_web", True) else None
                if alt_tool and not reassigned_tool:
                    final_action = "reassign_tool"
                    reassigned_tool = alt_tool
                    final_reason = f"Retry budget exceeded; reassigning task to '{alt_tool}'."
                else:
                    final_action = "mark_unavailable"
                    final_reason = f"Exhausted retries for '{current_task.get('title')}'; marking unavailable."

        # If agent chose mark_unavailable, update task status and decide next step cleanly
        if final_action == "mark_unavailable" and current_task:
            for t in task_plan:
                if t["task_id"] == current_task.get("task_id"):
                    t["status"] = "unavailable"
            remaining = [t for t in task_plan if t.get("status") == "pending"]
            final_action = "continue_next_task" if remaining else (
                "replan" if state.get("replan_count", 0) < 2 and not checks["has_min_evidence"] else "verify_and_complete"
            )
            final_reason = f"Marked '{current_task.get('title')}' unavailable; next: {final_action}."

        # Prevent replanning when pending tasks already exist unless explicitly requested after failure
        if final_action == "continue_next_task" and not pending_tasks:
            override = True
            if state.get("replan_count", 0) < 2 and not (
                checks["has_min_evidence"] and checks["meets_coverage_threshold"] and checks["no_missing_requirements"]
            ):
                final_action = "replan"
                final_reason = "No pending tasks left, but coverage/evidence still incomplete; replanning."
            else:
                final_action = "verify_and_complete"
                final_reason = "No pending tasks remain; proceeding to citation verification."

        if final_action == "replan" and state.get("replan_count", 0) >= 2:
            override = True
            final_action = "verify_and_complete"
            final_reason = "Re-plan limit reached; proceeding to verify available evidence."

        if final_action == "retry_or_rewrite" and not rewritten_query:
            topic = state.get("goal_analysis", {}).get("topic", state["raw_goal"])
            rewritten_query = f"{topic} {current_task.get('title', '')} detailed analysis".strip()

        outcome = DecisionOutcome(
            action=final_action,
            reason=final_reason,
            rewritten_query=rewritten_query,
            reassigned_tool=reassigned_tool,
            agent_proposed_action=proposed,
            programmatic_override=override,
            programmatic_checks=checks,
        )

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="decision",
        agent="decision_engine",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Decision: {outcome.action} — {outcome.reason}",
        data=outcome.model_dump(),
    )

    return {
        "task_plan": task_plan,
        "pending_tasks": [t for t in task_plan if t.get("status") == "pending"],
        "decision": outcome.model_dump(),
        "feedback": outcome.reason,
    }
