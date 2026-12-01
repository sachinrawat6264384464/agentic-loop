"""Repeatable evaluation suite measuring completion, citation grounding, and iterations."""

from __future__ import annotations

from pathlib import Path
import pytest

from app.core.logging import audit_session_trace, read_session_trace
from app.db.session import init_db
from app.rag.ingestion import ingest_document
from app.services.research_runner import build_initial_state, execute_research_session

EVAL_CASES = [
    {
        "id": "eval_rag_arch",
        "goal": "Research Agentic RAG architecture, retrieval strategies, and framework comparison.",
        "min_report_chars": 150,
    },
    {
        "id": "eval_hybrid_search",
        "goal": "Explain how Hybrid Search combines Qdrant vector search with BM25 and reranking.",
        "min_report_chars": 150,
    },
]


@pytest.mark.asyncio
async def test_repeatable_eval_dataset(tmp_path: Path) -> None:
    await init_db()
    kb = tmp_path / "kb.txt"
    kb.write_text(
        Path(__file__).resolve().parents[2].joinpath("sample_data", "sample_agentic_rag_notes.txt").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    ingest_document(file_path=kb)

    completed_count = 0
    total_iterations = 0
    for case in EVAL_CASES:
        sid = case["id"]
        state = build_initial_state(
            session_id=sid,
            user_id="eval-user",
            raw_goal=case["goal"],
            runtime_config={"llm_provider": "mock", "use_web": False, "use_rag": True, "enable_hitl": False},
        )
        res = await execute_research_session(sid, initial_state=state)
        audit = audit_session_trace(read_session_trace(sid))
        assert audit["healthy"] is True
        assert len(res["final_report"]) >= case["min_report_chars"]
        completed_count += 1
        total_iterations += res["iteration_count"]

    completion_rate = completed_count / len(EVAL_CASES)
    avg_iterations = total_iterations / len(EVAL_CASES)
    assert completion_rate == 1.0
    assert 1.0 <= avg_iterations <= 6.0
