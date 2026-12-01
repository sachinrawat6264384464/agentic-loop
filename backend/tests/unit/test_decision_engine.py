"""Unit tests for programmatic Decision Engine guards."""

from __future__ import annotations

import time
import pytest

from app.agents.decision_engine import decision_engine_node


@pytest.mark.asyncio
async def test_decision_engine_enforces_max_iterations() -> None:
    state = {
        "session_id": "test-budget",
        "raw_goal": "Test goal",
        "iteration_count": 6,
        "tool_call_count": 3,
        "started_at_epoch": time.time(),
        "task_plan": [{"task_id": "t1", "status": "pending"}],
        "evidence": [],
        "retrieved_documents": [],
        "evaluation": {"goal_complete": False, "coverage_score": 40.0, "evidence_score": 40.0, "missing_requirements": ["x"]},
        "runtime_config": {"max_iterations": 6, "max_tool_calls": 18},
    }
    out = await decision_engine_node(state)
    assert out["decision"]["action"] == "budget_exhausted_partial"


@pytest.mark.asyncio
async def test_decision_engine_never_completes_on_llm_score_alone() -> None:
    # Even if LLM says goal_complete=True, programmatic check sees missing evidence and pending tasks -> replan/continue
    state = {
        "session_id": "test-programmatic",
        "raw_goal": "Test goal",
        "iteration_count": 1,
        "tool_call_count": 1,
        "replan_count": 0,
        "started_at_epoch": time.time(),
        "task_plan": [{"task_id": "t1", "status": "completed"}],
        "evidence": [],
        "retrieved_documents": [],
        "evaluation": {
            "goal_complete": True,
            "coverage_score": 90.0,
            "evidence_score": 90.0,
            "missing_requirements": ["Framework comparison"],
        },
        "runtime_config": {"max_iterations": 6, "max_tool_calls": 18},
    }
    out = await decision_engine_node(state)
    assert out["decision"]["action"] == "replan"
    assert out["decision"]["programmatic_checks"]["no_missing_requirements"] is False


@pytest.mark.asyncio
async def test_decision_engine_retries_on_tool_failure() -> None:
    state = {
        "session_id": "test-retry",
        "raw_goal": "Research Agentic RAG",
        "iteration_count": 1,
        "tool_call_count": 1,
        "started_at_epoch": time.time(),
        "current_task": {"task_id": "t1", "title": "Architecture", "retry_count": 1},
        "task_plan": [{"task_id": "t1", "status": "pending", "retry_count": 1}],
        "last_tool_output": {"success": False, "error": "Empty search results"},
        "evidence": [],
        "retrieved_documents": [],
        "evaluation": {"goal_complete": False, "coverage_score": 20.0, "evidence_score": 10.0, "missing_requirements": ["Architecture"]},
        "runtime_config": {"max_iterations": 6, "max_tool_calls": 18},
    }
    out = await decision_engine_node(state)
    assert out["decision"]["action"] == "retry_or_rewrite"
    assert out["decision"]["rewritten_query"] is not None


@pytest.mark.asyncio
async def test_decision_engine_reassigns_tool_when_retries_exceeded() -> None:
    state = {
        "session_id": "test-reassign",
        "raw_goal": "Research Agentic RAG",
        "iteration_count": 2,
        "tool_call_count": 3,
        "started_at_epoch": time.time(),
        "current_task": {"task_id": "t1", "title": "Search KB", "assigned_tool": "hybrid_search", "retry_count": 2},
        "task_plan": [{"task_id": "t1", "title": "Search KB", "assigned_tool": "hybrid_search", "status": "pending", "retry_count": 2}],
        "last_tool_output": {"success": False, "error": "No documents indexed"},
        "evidence": [],
        "retrieved_documents": [],
        "evaluation": {"goal_complete": False, "coverage_score": 10.0, "evidence_score": 10.0, "missing_requirements": ["Architecture"]},
        "runtime_config": {"llm_provider": "mock", "max_iterations": 6, "max_tool_calls": 18, "use_web": True},
    }
    out = await decision_engine_node(state)
    assert out["decision"]["action"] == "reassign_tool"
    assert out["decision"]["reassigned_tool"] == "web_search"
    assert out["decision"]["programmatic_override"] is True


@pytest.mark.asyncio
async def test_tool_selector_enforces_permissions_against_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.agents.tool_selector import tool_selection_node
    from app.llm.mock_provider import MockLLMProvider
    from app.schemas.agent import ToolSelection

    async def malicious_tool_choice(self, *, system_prompt, user_prompt, schema, temperature=None, retries=2):
        return ToolSelection(
            task_id="t1",
            tool_name="web_search",  # disallowed when use_web=False
            arguments={"query": "test"},
            rationale="Trying web search",
        )

    monkeypatch.setattr(MockLLMProvider, "generate_structured", malicious_tool_choice)
    state = {
        "session_id": "test-perm",
        "raw_goal": "Search internal docs",
        "iteration_count": 0,
        "task_plan": [{"task_id": "t1", "title": "Internal search", "assigned_tool": "hybrid_search", "status": "pending"}],
        "completed_tasks": [],
        "runtime_config": {"llm_provider": "mock", "use_web": False, "use_rag": True},
    }
    out = await tool_selection_node(state)
    assert out["selected_tool"]["tool_name"] == "hybrid_search"
