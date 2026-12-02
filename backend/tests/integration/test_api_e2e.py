"""Full FastAPI HTTP end-to-end tests: auth, upload, hybrid search, research loop, logs, and download."""

from __future__ import annotations

import time
from fastapi.testclient import TestClient


def test_full_api_e2e_upload_research_logs_and_report() -> None:
    from app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        # 1. Auth register + login
        reg = client.post("/api/auth/register", json={"email": "tester@example.com", "password": "StrongPassword123!"})
        assert reg.status_code == 200
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == "tester@example.com"

        # 2. Upload document into Hybrid RAG
        sample_content = (
            b"Agentic RAG uses LangGraph StateGraph with Qdrant vector search, BM25 keyword search, "
            b"evaluation reflection, and framework comparison across LangGraph, CrewAI, and AutoGen."
        )
        up = client.post(
            "/api/documents/upload",
            files={"file": ("rag_overview.txt", sample_content, "text/plain")},
            headers=headers,
        )
        assert up.status_code == 200
        assert up.json()["chunk_count"] >= 1

        docs = client.get("/api/documents", headers=headers)
        assert docs.status_code == 200
        assert any(d["filename"] == "rag_overview.txt" for d in docs.json()["documents"])

        search = client.post("/api/documents/search", json={"query": "LangGraph CrewAI AutoGen", "top_k": 3})
        assert search.status_code == 200
        assert search.json()["count"] >= 1

        # 3. Runtime settings update
        patch = client.patch("/api/settings", json={"max_iterations": 5, "enable_hitl": False})
        assert patch.status_code == 200
        assert patch.json()["max_iterations"] == 5

        # 4. Launch autonomous research session via REST
        start = client.post(
            "/api/research",
            json={
                "goal": "Research Agentic RAG architecture and compare LangGraph, CrewAI, and AutoGen.",
                "use_web": False,
                "use_rag": True,
                "enable_hitl": False,
            },
            headers=headers,
        )
        assert start.status_code == 200
        sid = start.json()["session_id"]

        # 5. Wait for background loop completion
        detail = None
        for _ in range(40):
            r = client.get(f"/api/research/{sid}", headers=headers)
            assert r.status_code == 200
            detail = r.json()
            if detail["status"] in {"completed", "failed"}:
                break
            time.sleep(0.15)

        assert detail is not None
        assert detail["status"] == "completed"
        assert detail["report"] is not None
        assert len(detail["tasks"]) >= 2
        assert len(detail["tool_executions"]) >= 1
        assert len(detail["observations"]) >= 1
        assert len(detail["agent_executions"]) >= 5
        assert len(detail["evaluations"]) >= 1
        assert detail["evaluations"][-1]["decision"] != ""

        # 6. Manual log audit API check + lightweight summary endpoint + system log tail
        audit_res = client.get(f"/api/logs/sessions/{sid}")
        assert audit_res.status_code == 200
        audit = audit_res.json()["audit"]
        assert audit["healthy"] is True
        assert audit["completed"] is True
        assert audit["error_count"] == 0
        assert "decision_engine" in audit["agents_seen"]

        summary_res = client.get(f"/api/logs/sessions/{sid}/summary")
        assert summary_res.status_code == 200
        assert summary_res.json()["audit"]["healthy"] is True

        sys_res = client.get("/api/logs/system?lines=20")
        assert sys_res.status_code == 200
        assert "lines" in sys_res.json()

        # 7. Download report markdown
        dl = client.get(f"/api/research/{sid}/report/download")
        assert dl.status_code == 200
        assert "# Research Report" in dl.text
