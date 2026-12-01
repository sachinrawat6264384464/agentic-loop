"""Validated Pydantic schemas for agents, evaluations, and decisions."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class GoalAnalysis(BaseModel):
    """Structured output of the Goal Understanding Agent."""

    goal: str = Field(..., min_length=3)
    topic: str = Field(default="Research Topic")
    requirements: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    expected_output: str = "Structured research report with verified citations"
    success_criteria: list[str] = Field(default_factory=list)
    clarification_needed: bool = False
    clarification_questions: list[str] = Field(default_factory=list)


class PlannedTask(BaseModel):
    """A single decomposed research subtask."""

    task_id: str = "t1"
    title: str
    description: str = ""
    assigned_tool: str = "web_search"
    priority: int = Field(default=1, ge=1, le=10)
    complexity: Literal["low", "medium", "high"] = "medium"
    dependencies: list[str] = Field(default_factory=list)
    status: Literal["pending", "in_progress", "completed", "failed", "unavailable"] = "pending"
    retry_count: int = 0
    query_hint: str = ""


class TaskPlan(BaseModel):
    """Output of the Planning Agent."""

    strategy_summary: str
    tasks: list[PlannedTask] = Field(default_factory=list)


class ToolSelection(BaseModel):
    """Output of the Tool Selection Agent."""

    task_id: str
    tool_name: str
    arguments: dict[str, object] = Field(default_factory=dict)
    rationale: str = ""
    requires_hitl: bool = False
    hitl_reason: str = ""


class ObservationExtraction(BaseModel):
    """Compact schema for LLM extraction inside the Observation Agent."""

    summary: str = ""
    extracted_facts: list[str] = Field(default_factory=list)


class ObservationRecord(BaseModel):
    """Structured finding extracted by the Observation Agent."""

    task_id: str
    tool_name: str
    success: bool
    summary: str
    extracted_facts: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    source_titles: list[str] = Field(default_factory=list)
    error_message: str | None = None


class EvaluationResult(BaseModel):
    """Structured output of the Evaluation & Reflection Agent."""

    goal_complete: bool = False
    coverage_score: float = Field(default=50.0, ge=0.0, le=100.0)
    relevance_score: float = Field(default=50.0, ge=0.0, le=100.0)
    source_quality_score: float = Field(default=50.0, ge=0.0, le=100.0)
    evidence_score: float = Field(default=50.0, ge=0.0, le=100.0)
    missing_requirements: list[str] = Field(default_factory=list)
    unsupported_claims: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    next_action: str = "continue"
    reason: str = ""


class DecisionProposal(BaseModel):
    """Structured reasoning output proposed by the Decision Agent before programmatic checks."""

    action: Literal[
        "continue_next_task",
        "retry_or_rewrite",
        "reassign_tool",
        "search_additional_evidence",
        "replan",
        "mark_unavailable",
        "verify_and_complete",
    ]
    reason: str
    rewritten_query: str | None = None
    reassigned_tool: str | None = None


class DecisionOutcome(BaseModel):
    """Final Decision Engine outcome combining agent reasoning and programmatic guardrails."""

    action: Literal[
        "continue_next_task",
        "retry_or_rewrite",
        "reassign_tool",
        "search_additional_evidence",
        "replan",
        "request_human_approval",
        "mark_unavailable",
        "verify_and_complete",
        "budget_exhausted_partial",
    ]
    reason: str
    rewritten_query: str | None = None
    reassigned_tool: str | None = None
    agent_proposed_action: str | None = None
    programmatic_override: bool = False
    programmatic_checks: dict[str, bool] = Field(default_factory=dict)


class CitationCheck(BaseModel):
    """Verification result for an individual claim."""

    claim: str
    source_url: str | None = None
    source_title: str | None = None
    verified: bool
    confidence: float = Field(ge=0.0, le=1.0)
    note: str = ""


class VerificationReport(BaseModel):
    """Aggregate output from the Citation Verification Agent."""

    total_claims: int
    verified_claims: int
    unverified_claims: int
    checks: list[CitationCheck] = Field(default_factory=list)
    conflicting_notes: list[str] = Field(default_factory=list)
