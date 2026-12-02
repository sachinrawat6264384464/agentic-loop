"""Integration tests for LangGraph Agentic Loop, HITL, error recovery, and log auditing."""

from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import LLMUnavailableError
from app.core.logging import audit_session_trace, read_session_trace
from app.db.session import init_db
from app.llm.ollama import OllamaLLMProvider
from app.rag.ingestion import ingest_document
from app.schemas.tools import SourceItem, ToolExecutionOutput
from app.services.research_runner import build_initial_state, execute_research_session
from app.tools.registry import get_tool_registry


@pytest.mark.asyncio
async def test_full_agentic_loop_with_replan_and_trace_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    await init_db()
    # Index sample RAG file so hybrid_search returns genuine grounded chunks
    doc_file = tmp_path / "rag_notes.txt"
    doc_file.write_text(
        "Agentic RAG uses LangGraph conditional edges, Qdrant vector search, BM25 keyword retrieval, "
        "and framework comparisons across LangGraph, CrewAI, and AutoGen.",
        encoding="utf-8",
    )
    ingest_document(file_path=doc_file)

    # Stub WebSearchTool._run to avoid flaky network dependency during offline test
    async def fake_web_search(self, **kwargs):
        return ToolExecutionOutput(
            tool_name="web_search",
            success=True,
            items=[
                SourceItem(
                    source_type="web_search",
                    title="Agentic RAG Architecture Guide",
                    url="https://example.org/agentic-rag",
                    snippet="Agentic RAG combines planning, tool calling, observation, and reflection loops.",
                    content="Agentic RAG combines planning, tool calling, observation, and reflection loops.",
                    score=0.95,
                )
            ],
            raw_text="Agentic RAG combines planning, tool calling, observation, and reflection loops.",
        )

    web_tool = get_tool_registry().get("web_search")
    monkeypatch.setattr(web_tool, "_run", fake_web_search.__get__(web_tool, type(web_tool)))

    session_id = "integ-loop-001"
    state = build_initial_state(
        session_id=session_id,
        user_id="user-1",
        raw_goal="Research Agentic RAG architecture and compare LangGraph, CrewAI, and AutoGen.",
        runtime_config={"llm_provider": "mock", "max_iterations": 6, "max_tool_calls": 18, "enable_hitl": False, "use_web": True, "use_rag": True},
    )
    final_state = await execute_research_session(session_id, initial_state=state)

    assert final_state["execution_status"] == "completed"
    assert len(final_state["final_report"]) > 100
    assert final_state["iteration_count"] >= 2

    events = read_session_trace(session_id)
    audit = audit_session_trace(events)
    assert audit["healthy"] is True
    assert audit["completed"] is True
    assert "verify_and_complete" in audit["decisions"]
    assert "goal_understanding" in audit["agents_seen"]
    assert "decision_engine" in audit["agents_seen"]
    assert "citation_verifier" in audit["agents_seen"]


@pytest.mark.asyncio
async def test_hitl_pause_and_resume_flow(monkeypatch: pytest.MonkeyPatch) -> None:
    await init_db()
    web_fetch = get_tool_registry().get("web_fetch")

    async def fake_fetch(self, **kwargs):
        return ToolExecutionOutput(
            tool_name="web_fetch",
            success=True,
            items=[
                SourceItem(
                    source_type="web_fetch",
                    title="Fetched Doc Part 1",
                    url="https://example.org/doc",
                    snippet="Agentic loop details from fetched page.",
                    content="Agentic loop details from fetched page.",
                ),
                SourceItem(
                    source_type="web_fetch",
                    title="Fetched Doc Part 2",
                    url="https://example.org/doc#architecture",
                    snippet="Conditional routing and checkpointing in LangGraph.",
                    content="Conditional routing and checkpointing in LangGraph.",
                ),
            ],
        )

    monkeypatch.setattr(web_fetch, "_run", fake_fetch.__get__(web_fetch, type(web_fetch)))

    # Force planner to assign web_fetch so HITL triggers
    from app.llm.mock_provider import MockLLMProvider

    orig_gen = MockLLMProvider.generate_structured

    async def custom_gen(self, *, system_prompt, user_prompt, schema, temperature=None, retries=2):
        res = await orig_gen(self, system_prompt=system_prompt, user_prompt=user_prompt, schema=schema)
        if schema.__name__ == "TaskPlan":
            res.tasks = [res.tasks[0]]
            res.tasks[0].assigned_tool = "web_fetch"
            res.tasks[0].query_hint = "https://example.org/doc"
        if schema.__name__ == "EvaluationResult":
            res.goal_complete = True
            res.coverage_score = 90.0
            res.evidence_score = 90.0
            res.missing_requirements = []
        return res

    monkeypatch.setattr(MockLLMProvider, "generate_structured", custom_gen)

    session_id = "hitl-test-001"
    state = build_initial_state(
        session_id=session_id,
        user_id="user-1",
        raw_goal="Fetch https://example.org/doc and summarize.",
        runtime_config={"llm_provider": "mock", "enable_hitl": True, "max_iterations": 4, "use_web": True, "use_rag": True},
    )
    paused = await execute_research_session(session_id, initial_state=state)
    events_paused = read_session_trace(session_id)
    assert any(e["event_type"] == "hitl_paused" for e in events_paused)
    assert paused.get("execution_status") != "completed"

    # Resume with approval
    resumed = await execute_research_session(
        session_id,
        resume_payload={"decision": "approve", "note": "Approved by test"},
    )
    assert resumed["execution_status"] == "completed"
    events_resumed = read_session_trace(session_id)
    assert any(e["event_type"] == "hitl_resumed" for e in events_resumed)
    assert any(e["event_type"] == "workflow_completed" for e in events_resumed)


@pytest.mark.asyncio
async def test_local_ollama_unavailable_reports_clear_error() -> None:
    provider = OllamaLLMProvider(base_url="http://127.0.0.1:59999", model="llama3.1:8b")
    health = await provider.health_check()
    assert health["available"] is False
    with pytest.raises(LLMUnavailableError):
        await provider.generate_text(system_prompt="hi", user_prompt="test")


def test_fastapi_health_and_logs_endpoints() -> None:
    from app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["agent_count"] == 9
        assert len(body["agents"]) == 10
        assert len(body["tools"]) == 10

        logs_res = client.get("/api/logs/sessions")
        assert logs_res.status_code == 200
        assert "sessions" in logs_res.json()
