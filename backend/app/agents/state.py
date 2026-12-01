"""Shared LangGraph State definition for the Autonomous AI Research Agent."""

from __future__ import annotations

from typing import Any, TypedDict


class ResearchState(TypedDict, total=False):
    session_id: str
    user_id: str
    raw_goal: str
    instructions: str
    output_format: str

    goal_analysis: dict[str, Any]
    requirements: list[str]
    constraints: list[str]

    task_plan: list[dict[str, Any]]
    current_task: dict[str, Any] | None
    completed_tasks: list[dict[str, Any]]
    pending_tasks: list[dict[str, Any]]

    selected_tool: dict[str, Any] | None
    tool_calls: list[dict[str, Any]]
    last_tool_output: dict[str, Any] | None

    observations: list[dict[str, Any]]
    retrieved_documents: list[dict[str, Any]]
    evidence: list[dict[str, Any]]

    evaluation: dict[str, Any] | None
    decision: dict[str, Any] | None
    feedback: str

    iteration_count: int
    tool_call_count: int
    replan_count: int
    started_at_epoch: float
    execution_status: str

    hitl_approved: bool | None
    hitl_note: str

    verification_report: dict[str, Any] | None
    final_report: str
    citations: list[dict[str, Any]]
    errors: list[str]

    runtime_config: dict[str, Any]
