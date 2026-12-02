# Autonomous AI Research Agent

A production-oriented, observable **Autonomous AI Research Agent** built with **FastAPI**, **LangGraph**, **Hybrid RAG (Qdrant + BM25 + RRF + Reranker)**, **SQLAlchemy + Alembic**, and **Next.js**.

Unlike a static single-shot LLM wrapper, every research goal runs inside a genuine cyclic **Agentic Loop**:

`GOAL → PLAN → TOOL SELECTION → (OPTIONAL HITL) → ACTION → OBSERVATION → EVALUATION → DECISION → RE-PLAN OR VERIFY CITATIONS → FINAL REPORT`

---

## 1. Quick Local Setup (Windows / Without Paid API Keys)

### Prerequisites
- **Python 3.12** (already configured in `backend/.venv`)
- **Node.js 24+** (`frontend/node_modules` installed)
- **LLM**:
  - **Local (Free)**: Install [Ollama](https://ollama.com/download) and run:
    ```powershell
    ollama pull llama3.1:8b
    ```
  - **Or Cloud**: Set `LLM_PROVIDER=openai` and `OPENAI_API_KEY=...` in `.env`
  - **Or Deterministic Test Mode** (for testing the loop without Ollama/API key): pass `--provider mock` in CLI or set `LLM_PROVIDER=mock`.

### Create `.env`
```powershell
Copy-Item .env.example .env
```

---

## 2. How to Give Commands & See the Agentic Loop Working

### Option A — CLI (Fastest way to watch the loop & check logs)

```powershell
cd "d:\agentic loop\backend"

# 1. Check system health (LLM, DB, Qdrant, tools, logs folder)
.\.venv\Scripts\python.exe -m app.cli doctor

# 2. Index a sample document into Hybrid RAG (Qdrant + BM25)
.\.venv\Scripts\python.exe -m app.cli ingest .\sample_data\sample_agentic_rag_notes.txt

# 3. Run a research goal and watch every loop step live
.\.venv\Scripts\python.exe -m app.cli run "Research Agentic RAG in depth. Explain architecture, components, frameworks, and trade-offs."

# 4. List all sessions
.\.venv\Scripts\python.exe -m app.cli list-sessions

# 5. Manually inspect & audit a session's execution logs
.\.venv\Scripts\python.exe -m app.cli logs <SESSION_ID>
```

### Option B — Full Web Dashboard + API

**Terminal 1 (Backend):**
```powershell
cd "d:\agentic loop"
.\scripts\start_backend.ps1
```
**Terminal 2 (Frontend):**
```powershell
cd "d:\agentic loop"
.\scripts\start_frontend.ps1
```
Open **http://localhost:3000** in your browser:
- **3D Isometric Command Center Dashboard** (`/`): Interactive Three.js virtual office (`Left-drag`: rotate, `Right-drag`: pan, `Scroll`: zoom) showing all 9 specialized agents + HITL gate, `RAG Vault`, `Shared Brain`, `PIPELINE TODAY` wallboard, clickable **Agent Inspector Drawer**, and **`▶ Replay Working Flow`**.
- **New Research** (`/research/new`): Submit a goal, upload PDF/DOCX/TXT into RAG, toggle Web/RAG/HITL.
- **Live Loop & Logs** (`/research/<id>`): Watch SSE events stream in real time (current agent, iteration, tool calls, evaluation scores, decision routing, HITL approve/reject/modify/stop, and manual log audit).
- **Report** (`/reports/<id>`): View structured Markdown report, citation verification ledger, and download `.md`.

### Option C — Direct REST API (`curl` / PowerShell)

```powershell
# Start research
$res = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/research" `
  -ContentType "application/json" `
  -Body '{"goal":"Research Agentic RAG architecture and compare LangGraph vs CrewAI vs AutoGen","use_web":true,"use_rag":true}'

$sid = $res.session_id

# Check session status, tasks, evaluations & report
Invoke-RestMethod "http://127.0.0.1:8000/api/research/$sid"

# Check manual log health audit
Invoke-RestMethod "http://127.0.0.1:8000/api/logs/sessions/$sid"
```

---

## 3. How to Manually Check Logs (Is the Agent Working Properly?)

Every session writes a structured JSONL trace to:
`d:\agentic loop\logs\executions\<session_id>.jsonl`
plus a global system log at `d:\agentic loop\logs\system.log`.

### 1) CLI Log Audit
```powershell
.\scripts\check_logs.ps1 -SessionId <SESSION_ID>
```
What to look for in the **Execution Trace Table** and **Manual Verification Audit**:
- `healthy: True` & `completed: True` & `error_count: 0`
- `agents_seen` contains: `goal_understanding`, `planning`, `tool_selection`, `action_execution`, `observation_processing`, `evaluation_reflection`, `decision_engine`, `citation_verifier`, `final_report`
- `decisions` shows real conditional routing (e.g. `continue_next_task`, `replan`, `verify_and_complete`)
- Each `tool_result` event shows `item_count > 0` and `duration_ms`

### 2) Inspect Raw JSONL Directly
```powershell
Get-Content "d:\agentic loop\logs\executions\<SESSION_ID>.jsonl"
```

### 3) API / UI Log Inspector
- API: `GET http://127.0.0.1:8000/api/logs/sessions/<SESSION_ID>`
- API System Log Tail: `GET http://127.0.0.1:8000/api/logs/system?lines=100`
- Web UI: `/history` → **Inspect Logs**

---

## 4. Running Automated Tests & Evaluations

```powershell
cd "d:\agentic loop\backend"
.\.venv\Scripts\pytest.exe -v
```

---

## 5. Docker Deployment (Optional)

```powershell
docker compose up --build
```

---

## 6. Known Limitations & Future Improvements
- **Embeddings/Reranker**: `sentence-transformers` (PyTorch + BGE models) is listed under `[project.optional-dependencies] ml` in `backend/pyproject.toml`. Without it installed, the RAG pipeline automatically uses a lightweight 384-d deterministic hashing embedder + lexical reranker; install `pip install -e ".[ml]"` for full neural BGE embeddings & CrossEncoder reranking.
- **PDF Export**: Reports currently export as downloadable Markdown (`.md`); PDF rendering can be added via WeasyPrint/Playwright.
- **Redis**: Optional; falls back cleanly when no local Redis server is running.
