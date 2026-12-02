# n8n Local Automation Environment (Windows 11 + Docker Desktop + FastAPI)

Complete, resource-conscious local n8n automation environment configured for **Windows 11** (`8 GB RAM`, WSL2 backend), integrated with **FastAPI**, **PostgreSQL (port 5433)**, and **Next.js** demo components.

---

## 1. Environment & Installation Summary

- **OS:** Windows 11 Pro (64-bit)
- **Virtualization / WSL2:** Hyper-V active, WSL2 (`Ubuntu`) enabled
- **WSL2 Resource Limits (`%USERPROFILE%\.wslconfig`):**
  ```ini
  [wsl2]
  memory=2GB
  processors=2
  swap=1GB
  ```
- **Docker:** Docker Desktop `4.101.0` (Docker Engine `29.10.1`, Docker Compose `v5.8.1`)
- **n8n Image:** `n8nio/n8n:latest` (verified running version `3.4.2`)
- **Database:** SQLite (default n8n internal storage inside persistent volume `n8n_local_data`)
- **Timezone:** `Asia/Kolkata`
- **Access URL:** http://localhost:5678 (bound strictly to `127.0.0.1:5678`)

### Installation Commands Executed
1. Created `.wslconfig` with `memory=2GB`, `processors=2`, `swap=1GB` to protect the 8 GB RAM host.
2. Downloaded official Docker Desktop installer via `winget`:
   ```powershell
   winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
   ```
3. Ran the downloaded official installer in an Administrator PowerShell:
   ```powershell
   & "$env:TEMP\WinGet\Docker.DockerDesktop.4.101.0\Docker%20Desktop%20Installer.exe" install --accept-license --backend=wsl-2
   ```
4. Verified Docker Engine and Docker Compose:
   ```powershell
   docker --version
   docker compose version
   docker info
   ```

---

## 2. Project Structure

```text
n8n-local/
├── docker-compose.yml              # n8n service (127.0.0.1:5678, Asia/Kolkata, SQLite)
├── .env                            # Local secrets (gitignored - NEVER commit)
├── .env.example                    # Safe template without secrets
├── .gitignore                      # Excludes .env, logs, local DB files
├── README.md                       # This documentation
├── scripts/
│   └── start_fastapi_demo.ps1      # Starts FastAPI demo server
├── workflows/
│   ├── 00_health_check_demo.json                 # Basic Manual Trigger -> Edit Fields check
│   ├── 01_fastapi_signup_webhook.json            # FastAPI -> n8n -> Edit Fields -> Audit Log -> Respond
│   ├── 02_ollama_ai_agent_demo.json              # Webhook -> AI Agent -> Ollama Chat Model (qwen2.5:1.5b)
│   ├── 03_agentic_loop_monitor_and_digest.json   # Ops Monitor: Backend/Ollama Health + Failed Alerts + Latest Report Digest
│   └── 04_agentic_loop_research_runner.json      # Safe Launcher: Validation -> Health Guard -> Hybrid RAG Pre-Check -> /api/research
└── fastapi-demo/
    ├── app.py                      # FastAPI (/health, /signup, /internal/audit-log, /audit-logs)
    ├── requirements.txt
    ├── schema_postgres_demo.sql    # Optional PostgreSQL demo table (port 5433)
    └── nextjs_SignupForm.tsx       # Next.js client component snippet
```

---

## 3. Essential Docker Compose Commands

Run all commands inside `n8n-local/`:

```powershell
# Start n8n in background
docker compose up -d

# Check container status and health
docker compose ps

# View live n8n logs
docker compose logs -f n8n

# Restart n8n (keeps all workflows & credentials)
docker compose restart

# Stop and remove container (keeps persistent volume intact)
docker compose down
```

> **WARNING:** Never run `docker compose down -v` unless you intentionally want to wipe all n8n workflows, credentials, and execution history in `n8n_local_data`.

### First-Time UI Access
1. Ensure **Docker Desktop** is open and running (`Engine running`).
2. Open **http://localhost:5678** in your browser.
3. Complete the **Owner Account Setup** screen (`showSetupOnFirstLoad: true`).

---

## 4. Core n8n Architecture Concepts

| Concept | Meaning |
| --- | --- |
| **Workflow** | Directed graph of connected nodes that automates a process end-to-end. |
| **Node** | Single building block (trigger, action, transform, or AI step) receiving/outputting JSON items. |
| **Trigger** | First node that starts a workflow when an event occurs (Webhook, Schedule, Manual, App event). |
| **Webhook** | HTTP endpoint inside n8n that receives incoming `GET`/`POST` payloads from apps like FastAPI. |
| **HTTP Request** | Outbound REST API client node to call FastAPI (`host.docker.internal`), third-party APIs, etc. |
| **Schedule Trigger** | Cron/interval trigger for recurring jobs (daily reports, polling, cleanup). |
| **IF** | Conditional binary router (`true` branch vs `false` branch). |
| **Switch** | Multi-branch router based on rules/expressions (e.g., `role === 'admin'`). |
| **Code** | Custom JavaScript (or external Python runner) node for complex transformations. |
| **Merge** | Combines data streams from two branches (append, combine by key, wait for both). |
| **Loop Over Items** | Processes large arrays in controlled batches (rate-limit safe). |
| **Error Handling** | Error Workflow trigger + per-node Retry/Continue On Fail settings to catch failures cleanly. |
| **Execution History** | Audit log of every run, per-node input/output JSON, timestamps, and errors (auto-pruned after 7 days / 1000 runs here). |
| **Credentials** | Encrypted secrets (API keys, Header Auth, Postgres passwords) encrypted with `N8N_ENCRYPTION_KEY`. |
| **AI Agent** | LLM-driven node that plans tool calls (HTTP, Postgres, Vector/RAG, MCP) dynamically. |

### How n8n Communicates with External Apps
- **Inbound:** External apps push JSON to n8n via **Webhook** nodes (`http://localhost:5678/webhook/...`), or n8n polls APIs on a **Schedule Trigger**.
- **Outbound:** n8n pushes/fetches data via **HTTP Request**, **Postgres**, **Gmail**, or **MCP** nodes using encrypted **Credentials**.

---

## 5. Local Development Networking (`localhost` vs `host.docker.internal`)

`localhost` always means **the current machine/container**. Because n8n runs inside a Linux Docker container while FastAPI and PostgreSQL run on your Windows host:

| Source | Target | Address to Use |
| --- | --- | --- |
| Windows Browser | n8n UI | `http://localhost:5678` |
| FastAPI on Windows | n8n Webhook | `http://localhost:5678/webhook/user-signup` |
| n8n Docker Container | FastAPI on Windows | `http://host.docker.internal:8001` |
| n8n Docker Container | PostgreSQL on Windows | `host.docker.internal` port `5433` |

### Test Webhook URL vs Production Webhook URL
- **Test Webhook URL (`/webhook-test/user-signup`):** Only active temporarily while clicking **"Listen for test event"** in the n8n editor; displays live payload in UI for debugging.
- **Production Webhook URL (`/webhook/user-signup`):** Always active whenever the workflow is **Published / Active**; runs silently in background and logs to Execution History.

---

## 6. FastAPI Integration & Automated User Registration Demo

> **Port Note:** Port `8000` on this laptop was already in use by an existing `uvicorn app.main:app` process, so the demo FastAPI server defaults to **port `8001`** (`http://127.0.0.1:8001`) to avoid conflicts.

### Architecture
```text
Next.js (SignupForm.tsx)
   │  POST /signup (JSON)
   ▼
FastAPI (127.0.0.1:8001)  ──►  Validates payload (Pydantic) & saves user (JSONL or PostgreSQL 5433)
   │  POST http://localhost:5678/webhook/user-signup  (Header: X-Webhook-Secret)
   ▼
n8n Docker (127.0.0.1:5678)
   ├─ 1. Webhook (Header Auth verified via encrypted "FastAPI Webhook Secret" credential)
   ├─ 2. Edit Fields (Generates mock welcome + admin notifications in Asia/Kolkata time)
   ├─ 3. HTTP Request -> POST http://host.docker.internal:8001/internal/audit-log
   └─ 4. Respond to Webhook -> Returns structured JSON to FastAPI
```

### Start & Test FastAPI Demo
1. Start FastAPI in a terminal:
   ```powershell
   cd "d:\agentic loop\n8n-local"
   .\scripts\start_fastapi_demo.ps1
   ```
2. Test `GET /health`:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8001/health
   ```
3. Test `POST /signup`:
   ```powershell
   $body = '{"full_name":"Aarav Sharma","email":"aarav.demo@example.com","role":"automation_learner","company":"LocalLab"}'
   Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/signup -ContentType "application/json" -Body $body
   ```
4. Verify audit logs:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8001/audit-logs
   ```

---

## 7. PostgreSQL Integration (Existing Local Port `5433`)

Your existing `postgresql-x64-13` service on Windows listens on `0.0.0.0:5433` and is reachable from inside the `n8n-local` container via `host.docker.internal:5433`.

### Configure PostgreSQL Credential in n8n UI
1. In n8n UI (`http://localhost:5678`), go to **Credentials → Add Credential → Postgres**.
2. Fill in:
   - **Host:** `host.docker.internal`
   - **Database:** `<your_demo_database_name>`
   - **User:** `<your_postgres_user>`
   - **Password:** `<your_postgres_password>` (stored encrypted by `N8N_ENCRYPTION_KEY`)
   - **Port:** `5433`
   - **SSL:** `Disable` (for local-only Windows dev)
3. Click **Save** — n8n will verify the connection.

### Enable PostgreSQL Persistence in FastAPI Demo (Optional)
1. Confirm or create a dedicated demo database on port `5433` and run `fastapi-demo/schema_postgres_demo.sql`.
2. Add `DEMO_POSTGRES_DSN` to `n8n-local/.env` (never commit `.env`):
   ```env
   DEMO_POSTGRES_DSN=postgresql://<user>:<password>@localhost:5433/<demo_db>
   ```
3. Test a `SELECT` query in n8n's **Postgres** node only after confirming the demo table exists.

---

## 8. Backup & Restore

All n8n workflows, encrypted credentials, and SQLite DB live in the named Docker volume `n8n_local_data` (`/home/node/.n8n`).

```powershell
# Export all workflows to JSON
docker exec n8n-local n8n export:workflow --all --output=/tmp/workflows_backup.json
docker cp n8n-local:/tmp/workflows_backup.json .\workflows_backup.json

# Backup entire persistent Docker volume to a compressed tar archive
docker run --rm -v n8n_local_data:/data -v "${PWD}:/backup" alpine tar czf /backup/n8n_data_backup.tar.gz -C /data .
```

> Keep `.env` (`N8N_ENCRYPTION_KEY`) backed up safely alongside volume backups — without the exact `N8N_ENCRYPTION_KEY`, exported/stored credentials cannot be decrypted.

---

## 9. Security Practices

- **Localhost-only port binding:** `127.0.0.1:5678:5678` prevents LAN/public access.
- **Strong secrets:** `N8N_ENCRYPTION_KEY` (256-bit hex) and `N8N_WEBHOOK_SECRET` live only in `.env`.
- **Authenticated webhooks:** `Webhook` node enforces `httpHeaderAuth` (`X-Webhook-Secret`); unauthenticated calls are rejected with `403`.
- **Node `$env` protection:** Kept n8n's default `N8N_BLOCK_ENV_ACCESS_IN_NODE=true` enabled instead of disabling security; secrets are stored inside n8n Credentials.
- **Public webhooks warning:** Never expose port `5678` directly via router port-forwarding. For temporary external webhook testing (e.g., Stripe/GitHub callbacks), use an authenticated tunnel (like Cloudflare Tunnel) and disable it immediately after testing.

---

## 10. Troubleshooting

| Issue | Root Cause | Fix |
| --- | --- | --- |
| `docker` / `npipe:////./pipe/dockerDesktopLinuxEngine` not found | Docker Desktop app is not running | Open **Docker Desktop** from Windows Start Menu and wait for `Engine running`. |
| `access to env vars denied` inside n8n workflow | n8n `3.x` blocks `$env` in workflow expressions by default | Store secrets in **n8n Credentials** (`httpHeaderAuth`) instead of `$env` expressions. |
| `--activeState=fromJson` failed on `n8n import:workflow` | Flag is only for queue/multi-main mode | Use `n8n import:workflow --input=...` followed by `n8n publish:workflow --id=...`. |
| `host.docker.internal` cannot reach host app | Host app firewall or wrong port | Ensure target service is running on the expected host port (`8001` for demo FastAPI, `5433` for Postgres). |
| High RAM usage on 8 GB laptop | Uncapped WSL2 VM memory | Keep `%USERPROFILE%\.wslconfig` set to `memory=2GB`, `processors=2`, `swap=1GB`. |

---

## 11. Local Ollama AI Setup (Zero Paid API Keys)

Ollama (`0.40.19`) runs locally on Windows (`http://127.0.0.1:11434`) with model `qwen2.5:1.5b` and is reachable from inside `n8n-local` via `http://host.docker.internal:11434`.

1. **n8n Assistant (`http://localhost:5678/assistant`):**
   Pre-configured via environment variables in `docker-compose.yml` and `.env`:
   - `N8N_INSTANCE_AI_ENABLED=true`
   - `N8N_INSTANCE_AI_MODEL=openai/qwen2.5:1.5b`
   - `N8N_INSTANCE_AI_MODEL_URL=http://host.docker.internal:11434/v1`
   - `N8N_INSTANCE_AI_MODEL_API_KEY=ollama`
   *(Note: If you ever fill the UI modal manually, choose **Provider:** `Self-hosted or OpenAI-compatible endpoint`, **Base URL:** `http://host.docker.internal:11434/v1`, **API key:** `ollama`, **Model:** `qwen2.5:1.5b`.)*
   - **About "Add a code sandbox" (`http://sandbox.internal:3200`):** Close/skip this modal on an 8 GB RAM laptop. The optional n8n Assistant sandbox requires a separate `privileged: true` Docker-in-Docker multi-container stack (`4+ GB` RAM) or a paid Daytona account. All normal workflows and **AI Agent + Ollama** workflows run without it.
2. **n8n Workflows (`Local Ollama (host.docker.internal)` credential + `02_ollama_ai_agent_demo.json`):**
   - Credential type: **Ollama** (`baseUrl = http://host.docker.internal:11434`, no API key needed).
   - Workflow `02 - Local Ollama AI Agent (qwen2.5:1.5b)` is published at `POST http://localhost:5678/webhook/ollama-agent` (secured with `X-Webhook-Secret`).
   - **Use in your own workflow:** Open `http://localhost:5678/home/workflows` → add **Manual/Chat Trigger** → add **AI Agent** → connect **Ollama Chat Model** → select credential **`Local Ollama (host.docker.internal)`** and model **`qwen2.5:1.5b`**.

### Current Verified Connectivity Summary

| Component | Endpoint / Target | Status |
| --- | --- | --- |
| **n8n UI & Engine** | `http://localhost:5678` (`127.0.0.1:5678`) | Running & healthy (`SQLite` persisted in `n8n_local_data`) |
| **Local Ollama** | `http://host.docker.internal:11434` (`qwen2.5:1.5b`) | Connected & verified (`200 OK`) |
| **Agentic Loop Backend** | `http://host.docker.internal:8000` | Live (`03` Monitor & `04` Research Launcher verified against `/api/*`) |
| **FastAPI Demo** | `http://127.0.0.1:8001` ↔ `localhost:5678` | Tested E2E (start on demand via `.\scripts\start_fastapi_demo.ps1`) |
| **PostgreSQL 13** | `host.docker.internal:5433` | Port reachable (`OPEN`); add Postgres credential in n8n UI when ready |

### Project-Specific Automations (`d:\agentic loop` on port `8000`)
1. **`03 - Agentic Loop Ops Monitor & Report Digest`** (`POST http://localhost:5678/webhook/agentic-monitor`, Header `X-Webhook-Secret`):
   - Checks `/api/health`, `/api/research`, and `/api/logs/sessions` in one run.
   - Detects failed sessions (`error_count`), `paused_hitl` approvals, and builds a structured digest of the latest completed report (evaluation scores, verified citations, preview, and download URL).
2. **`04 - Agentic Loop RAG Pre-Check & Research Launcher`** (`POST http://localhost:5678/webhook/agentic-research`, Header `X-Webhook-Secret`):
   - Validates `goal`, verifies backend + Ollama `model_ready`, queries `/api/documents/search` (Hybrid RAG Qdrant + BM25) first, supports `"dry_run": true`, and otherwise launches `/api/research` returning `session_id`, `stream_url`, `ui_live_url`, and `report_download_url`.

---

## 12. Next Learning Roadmap (On Demand)

Once you are comfortable with this setup, we can add demonstrations one by one:
1. **Gmail & Google Sheets:** OAuth2 credentials + sending real welcome emails / logging rows.
2. **REST APIs:** Pagination, retries, rate-limit loops (`Loop Over Items`).
3. **PostgreSQL & Redis:** Deduplication, caching, job queues.
4. **AI APIs & AI Agents:** Tool-calling agents with Ollama (local) or OpenAI/Gemini APIs.
5. **RAG, Vector DBs & MCP:** Connecting Qdrant (already in your main project) and MCP servers to n8n workflows.
