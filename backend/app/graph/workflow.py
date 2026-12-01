"""LangGraph StateGraph assembling the genuine Agentic Loop + HITL + checkpointing."""

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.action_agent import action_execution_node
from app.agents.citation_verifier import citation_verification_node
from app.agents.decision_engine import decision_engine_node
from app.agents.evaluation_agent import evaluation_node
from app.agents.goal_agent import goal_understanding_node
from app.agents.observation_agent import observation_node
from app.agents.planner_agent import planning_node
from app.agents.report_agent import final_report_node
from app.agents.state import ResearchState
from app.agents.tool_selector import tool_selection_node
from app.core.config import get_settings
from app.services.event_bus import get_event_bus


async def hitl_approval_node(state: ResearchState) -> dict[str, Any]:
    """Pause execution via LangGraph interrupt() when a sensitive tool needs approval."""
    selection = state.get("selected_tool") or {}
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()

    await bus.emit(
        session_id=session_id,
        event_type="hitl_paused",
        agent="human_approval_gate",
        iteration=iteration,
        status="warning",
        message=f"Paused for human approval: {selection.get('hitl_reason') or selection.get('tool_name')}",
        data={"selected_tool": selection},
    )

    human_response = interrupt(
        {
            "reason": selection.get("hitl_reason", "Approval required for tool execution"),
            "tool": selection.get("tool_name"),
            "arguments": selection.get("arguments", {}),
            "task": state.get("current_task"),
        }
    )

    decision = str((human_response or {}).get("decision", "approve")).lower()
    note = str((human_response or {}).get("note", ""))

    await bus.emit(
        session_id=session_id,
        event_type="hitl_resumed",
        agent="human_approval_gate",
        iteration=iteration,
        message=f"Human decision received: {decision}",
        data={"decision": decision, "note": note},
    )

    if decision == "approve":
        return {"hitl_approved": True, "hitl_note": note, "execution_status": "executing"}
    if decision == "modify":
        return {
            "hitl_approved": False,
            "hitl_note": (human_response or {}).get("modified_plan_instructions", note),
            "feedback": (human_response or {}).get("modified_plan_instructions", note),
            "execution_status": "planning",
        }
    # reject or stop -> mark task unavailable or stop to report
    task_plan = [dict(t) for t in state.get("task_plan", [])]
    curr = state.get("current_task") or {}
    for t in task_plan:
        if t["task_id"] == curr.get("task_id"):
            t["status"] = "unavailable"
    return {
        "hitl_approved": False,
        "hitl_note": f"Rejected by user: {note}",
        "task_plan": task_plan,
        "execution_status": "stopping" if decision == "stop" else "executing",
    }


def _route_after_tool_selection(state: ResearchState) -> str:
    selection = state.get("selected_tool")
    if not selection:
        return "evaluation_reflection"
    if selection.get("requires_hitl"):
        return "human_approval_gate"
    return "action_execution"


def _route_after_hitl(state: ResearchState) -> str:
    status = state.get("execution_status")
    if status == "planning":
        return "planning"
    if status == "stopping":
        return "citation_verification"
    if state.get("hitl_approved"):
        return "action_execution"
    return "decision_engine"


def _route_after_decision(state: ResearchState) -> str:
    action = (state.get("decision") or {}).get("action", "verify_and_complete")
    if action in {
        "continue_next_task",
        "retry_or_rewrite",
        "reassign_tool",
        "search_additional_evidence",
    }:
        return "tool_selection"
    if action == "replan":
        return "planning"
    return "citation_verification"


def build_research_graph(checkpointer: Any | None = None):
    """Build and compile the LangGraph StateGraph with conditional edges and checkpointing."""
    graph = StateGraph(ResearchState)

    graph.add_node("goal_understanding", goal_understanding_node)
    graph.add_node("planning", planning_node)
    graph.add_node("tool_selection", tool_selection_node)
    graph.add_node("human_approval_gate", hitl_approval_node)
    graph.add_node("action_execution", action_execution_node)
    graph.add_node("observation_processing", observation_node)
    graph.add_node("evaluation_reflection", evaluation_node)
    graph.add_node("decision_engine", decision_engine_node)
    graph.add_node("citation_verification", citation_verification_node)
    graph.add_node("final_report", final_report_node)

    graph.add_edge(START, "goal_understanding")
    graph.add_edge("goal_understanding", "planning")
    graph.add_edge("planning", "tool_selection")

    graph.add_conditional_edges(
        "tool_selection",
        _route_after_tool_selection,
        {
            "human_approval_gate": "human_approval_gate",
            "action_execution": "action_execution",
            "evaluation_reflection": "evaluation_reflection",
        },
    )
    graph.add_conditional_edges(
        "human_approval_gate",
        _route_after_hitl,
        {
            "action_execution": "action_execution",
            "planning": "planning",
            "decision_engine": "decision_engine",
            "citation_verification": "citation_verification",
        },
    )

    graph.add_edge("action_execution", "observation_processing")
    graph.add_edge("observation_processing", "evaluation_reflection")
    graph.add_edge("evaluation_reflection", "decision_engine")

    graph.add_conditional_edges(
        "decision_engine",
        _route_after_decision,
        {
            "tool_selection": "tool_selection",
            "planning": "planning",
            "citation_verification": "citation_verification",
        },
    )

    graph.add_edge("citation_verification", "final_report")
    graph.add_edge("final_report", END)

    if checkpointer is None:
        checkpointer = MemorySaver()

    return graph.compile(checkpointer=checkpointer)
