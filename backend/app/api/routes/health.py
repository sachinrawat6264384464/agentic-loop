"""Health and system diagnostics endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings
from app.llm.factory import get_llm_provider
from app.tools.registry import get_tool_registry

router = APIRouter(prefix="/api/health", tags=["health"])

AGENT_CATALOG = [
    {
        "step": 1,
        "id": "goal_understanding",
        "name": "Goal Understanding Agent",
        "stage": "Intake",
        "uses_llm": True,
        "role": "Parses the user's natural-language request into a structured goal, topic, requirements, constraints, and success criteria.",
        "output": "GoalAnalysis",
        "file": "app/agents/goal_agent.py",
    },
    {
        "step": 2,
        "id": "planning",
        "name": "Planning Agent",
        "stage": "Plan / Re-plan",
        "uses_llm": True,
        "role": "Decomposes the goal into prioritized subtasks with dependencies and tool assignments, and creates follow-up tasks when gaps remain.",
        "output": "TaskPlan",
        "file": "app/agents/planner_agent.py",
    },
    {
        "step": 3,
        "id": "tool_selection",
        "name": "Tool Selection Agent",
        "stage": "Agentic Loop",
        "uses_llm": True,
        "role": "Chooses the best permitted tool (web_search, web_fetch, hybrid_search, pdf_reader, etc.) and arguments for the current subtask.",
        "output": "ToolSelection",
        "file": "app/agents/tool_selector.py",
    },
    {
        "step": 4,
        "id": "human_approval_gate",
        "name": "Human-in-the-Loop Gate",
        "stage": "Safety Gate",
        "uses_llm": False,
        "role": "Pauses workflow via LangGraph interrupt() before sensitive actions (like web_fetch when HITL is enabled) until user approves, modifies, rejects, or stops.",
        "output": "HITL Decision",
        "file": "app/graph/workflow.py",
    },
    {
        "step": 5,
        "id": "action_execution",
        "name": "Action Execution Agent",
        "stage": "Agentic Loop",
        "uses_llm": False,
        "role": "Runs the selected tool with per-tool timeouts, exponential-backoff retries, and automatic RAG-to-web fallback when permitted.",
        "output": "ToolExecutionOutput",
        "file": "app/agents/action_agent.py",
    },
    {
        "step": 6,
        "id": "observation_processing",
        "name": "Observation Agent",
        "stage": "Agentic Loop",
        "uses_llm": True,
        "role": "Extracts factual findings from untrusted tool output, anchors exact source URLs/titles, and updates completed vs. pending tasks.",
        "output": "ObservationRecord",
        "file": "app/agents/observation_agent.py",
    },
    {
        "step": 7,
        "id": "evaluation_reflection",
        "name": "Evaluation & Reflection Agent",
        "stage": "Agentic Loop",
        "uses_llm": True,
        "role": "Scores coverage, relevance, source quality, and evidence (0-100), and detects missing requirements or contradictions.",
        "output": "EvaluationResult",
        "file": "app/agents/evaluation_agent.py",
    },
    {
        "step": 8,
        "id": "decision_engine",
        "name": "Decision Engine Agent",
        "stage": "Routing & Guards",
        "uses_llm": True,
        "role": "Combines LLM reasoning with hard programmatic guardrails to choose: continue, retry/rewrite query, reassign tool, search more, replan, mark unavailable, or complete.",
        "output": "DecisionOutcome",
        "file": "app/agents/decision_engine.py",
    },
    {
        "step": 9,
        "id": "citation_verifier",
        "name": "Citation Verification Agent",
        "stage": "Verification",
        "uses_llm": False,
        "role": "Cross-checks every extracted claim against retrieved evidence and marks verified vs. unverified claims with confidence scores.",
        "output": "VerificationReport",
        "file": "app/agents/citation_verifier.py",
    },
    {
        "step": 10,
        "id": "final_report",
        "name": "Final Response Agent",
        "stage": "Synthesis",
        "uses_llm": True,
        "role": "Combines verified findings, comparison tables, unavailable areas, and grounded citations into the final Markdown report.",
        "output": "Markdown Report",
        "file": "app/agents/report_agent.py",
    },
]


@router.get("")
async def health_check() -> dict:
    settings = get_settings()
    llm_status = await get_llm_provider().health_check()
    registry = get_tool_registry()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "llm": llm_status,
        "database_backend": "sqlite" if settings.database_url.startswith("sqlite") else "postgresql",
        "qdrant_mode": settings.qdrant_url or f"embedded:{settings.qdrant_path}",
        "tools_registered": registry.list_names(),
        "tools": registry.describe_all(),
        "agent_count": 9,
        "workflow_node_count": len(AGENT_CATALOG),
        "agents": AGENT_CATALOG,
        "log_dir": str(settings.log_dir),
    }
