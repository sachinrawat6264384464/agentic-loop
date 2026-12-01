"""API request and response schemas for research sessions, HITL, logs, and reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


class ResearchCreateRequest(BaseModel):
    goal: str = Field(..., min_length=5, max_length=4000)
    instructions: str = ""
    output_format: Literal["markdown", "executive_brief", "technical_deep_dive"] = "markdown"
    max_iterations: int | None = Field(default=None, ge=1, le=25)
    max_tool_calls: int | None = Field(default=None, ge=1, le=100)
    enable_hitl: bool | None = None
    use_rag: bool = True
    use_web: bool = True


class HITLDecisionRequest(BaseModel):
    decision: Literal["approve", "reject", "modify", "stop"]
    note: str = ""
    modified_plan_instructions: str = ""


class SessionSummary(BaseModel):
    id: str
    title: str
    status: str
    iteration_count: int
    tool_call_count: int
    created_at: datetime
    updated_at: datetime


class SessionDetailResponse(BaseModel):
    id: str
    title: str
    status: str
    iteration_count: int
    tool_call_count: int
    goal: dict[str, Any] | None = None
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    evaluations: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    report: dict[str, Any] | None = None
    pending_hitl: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class TraceAuditResponse(BaseModel):
    session_id: str
    audit: dict[str, Any]
    events: list[dict[str, Any]]


class SettingsUpdateRequest(BaseModel):
    llm_provider: Literal["ollama", "openai", "openrouter", "gemini_compat", "mock"] | None = None
    ollama_model: str | None = None
    openai_model: str | None = None
    max_iterations: int | None = Field(default=None, ge=1, le=25)
    max_tool_calls: int | None = Field(default=None, ge=1, le=100)
    enable_hitl: bool | None = None
    use_reranker: bool | None = None
