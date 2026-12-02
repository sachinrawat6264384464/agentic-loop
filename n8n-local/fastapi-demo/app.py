"""FastAPI <-> n8n Local Integration & Automated User Registration Demo."""

from __future__ import annotations

import hmac
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field

BASE_DIR = Path(__file__).resolve().parent
N8N_LOCAL_DIR = BASE_DIR.parent
AUDIT_LOG_FILE = BASE_DIR / "execution_audit.jsonl"
DEMO_USERS_FILE = BASE_DIR / "demo_users.jsonl"


def _load_env_file(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env without overriding real env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file(N8N_LOCAL_DIR / ".env")

N8N_WEBHOOK_URL = os.getenv(
    "N8N_SIGNUP_WEBHOOK_URL",
    "http://localhost:5678/webhook/user-signup",
)
N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")
DEMO_POSTGRES_DSN = os.getenv("DEMO_POSTGRES_DSN", "")

app = FastAPI(
    title="FastAPI <-> n8n Local Automation Demo",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SignupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    role: str = Field(default="learner", min_length=2, max_length=40)
    company: str | None = Field(default=None, max_length=100)


class AuditLogRequest(BaseModel):
    workflow_id: str | None = None
    execution_id: str | None = None
    user_id: str
    email: EmailStr
    welcome_message: str
    admin_alert: str
    notification_mode: str = "mock"
    processed_at: str | None = None


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _save_user_to_postgres_if_configured(user_record: dict[str, Any]) -> str:
    """Optionally persist demo user to PostgreSQL (port 5433) only when DEMO_POSTGRES_DSN is explicitly set."""
    if not DEMO_POSTGRES_DSN:
        _append_jsonl(DEMO_USERS_FILE, user_record)
        return "local_demo_jsonl"

    import psycopg  # imported lazily only when explicitly configured

    with psycopg.connect(DEMO_POSTGRES_DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO demo_users (user_id, full_name, email, role, company, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    user_record["user_id"],
                    user_record["full_name"],
                    user_record["email"],
                    user_record["role"],
                    user_record["company"],
                    user_record["created_at"],
                ),
            )
        conn.commit()
    return "postgresql"


@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "fastapi-n8n-demo",
        "n8n_webhook_url": N8N_WEBHOOK_URL,
        "webhook_secret_configured": bool(N8N_WEBHOOK_SECRET),
        "postgres_configured": bool(DEMO_POSTGRES_DSN),
    }


@app.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(payload: SignupRequest) -> dict[str, Any]:
    if not N8N_WEBHOOK_SECRET:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="N8N_WEBHOOK_SECRET is not configured in n8n-local/.env",
        )

    user_record = {
        "user_id": str(uuid.uuid4()),
        "full_name": payload.full_name.strip(),
        "email": payload.email.lower(),
        "role": payload.role.strip(),
        "company": payload.company.strip() if payload.company else None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    storage_backend = _save_user_to_postgres_if_configured(user_record)

    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Secret": N8N_WEBHOOK_SECRET,
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(N8N_WEBHOOK_URL, json=user_record, headers=headers)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not reach n8n webhook at {N8N_WEBHOOK_URL}: {exc}",
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"n8n webhook returned {resp.status_code}: {resp.text}",
        )

    try:
        n8n_body = resp.json()
    except ValueError:
        n8n_body = {"raw": resp.text}

    return {
        "status": "registered",
        "storage_backend": storage_backend,
        "user": user_record,
        "n8n_response": n8n_body,
    }


@app.post("/internal/audit-log")
async def record_audit_log(
    payload: AuditLogRequest,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    if not N8N_WEBHOOK_SECRET or not x_webhook_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing webhook secret")
    if not hmac.compare_digest(x_webhook_secret, N8N_WEBHOOK_SECRET):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret")

    entry = {
        "logged_at": datetime.now(timezone.utc).isoformat(),
        **payload.model_dump(),
    }
    _append_jsonl(AUDIT_LOG_FILE, entry)
    return {"status": "logged", "entry": entry}


@app.get("/audit-logs")
async def list_audit_logs(limit: int = 20) -> dict[str, Any]:
    if not AUDIT_LOG_FILE.exists():
        return {"count": 0, "items": []}
    lines = AUDIT_LOG_FILE.read_text(encoding="utf-8").splitlines()
    items = [json.loads(line) for line in lines[-limit:]]
    return {"count": len(items), "items": items}
