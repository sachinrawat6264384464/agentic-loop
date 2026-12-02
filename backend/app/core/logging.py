"""Structured execution logging and manual log inspection utilities.

Every research session writes:
1. Structured JSONL events to `logs/executions/<session_id>.jsonl`
2. A global system log at `logs/system.log`
3. Live stdout/console logs via structlog + Rich formatting

This makes it straightforward to watch the agentic loop live or manually audit
past runs to verify whether planning, tool calls, evaluations, and decisions worked.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from app.core.config import get_settings


def configure_logging() -> None:
    """Initialize structlog and standard library logging."""
    settings = get_settings()
    settings.ensure_directories()

    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    system_log_path = settings.log_dir / "system.log"

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(system_log_path, encoding="utf-8"),
        ],
        force=True,
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)


class ExecutionTraceLogger:
    """Append-only JSONL trace logger for a single research session."""

    def __init__(self, session_id: str, log_dir: Path | None = None) -> None:
        settings = get_settings()
        base_dir = log_dir or settings.log_dir
        self.exec_dir = base_dir / "executions"
        self.exec_dir.mkdir(parents=True, exist_ok=True)
        self.session_id = session_id
        self.trace_path = self.exec_dir / f"{session_id}.jsonl"
        self._logger = get_logger(f"trace.{session_id[:8]}")

    def log_event(
        self,
        *,
        event_type: str,
        agent: str,
        iteration: int,
        status: str = "ok",
        message: str = "",
        data: dict[str, Any] | None = None,
        duration_ms: int | None = None,
    ) -> dict[str, Any]:
        """Persist one structured execution event to JSONL and system log."""
        record: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "session_id": self.session_id,
            "iteration": iteration,
            "agent": agent,
            "event_type": event_type,
            "status": status,
            "message": message,
            "duration_ms": duration_ms,
            "data": data or {},
        }
        with self.trace_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")

        self._logger.info(
            "agentic_event",
            session_id=self.session_id,
            iteration=iteration,
            agent=agent,
            event_type=event_type,
            status=status,
            msg=message,
            duration_ms=duration_ms,
        )
        return record


def read_session_trace(session_id: str, log_dir: Path | None = None) -> list[dict[str, Any]]:
    """Read all JSONL trace events for a session."""
    settings = get_settings()
    trace_path = (log_dir or settings.log_dir) / "executions" / f"{session_id}.jsonl"
    if not trace_path.exists():
        return []
    events: list[dict[str, Any]] = []
    with trace_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                events.append({"event_type": "corrupt_log_line", "raw": line, "status": "error"})
    return events


def audit_session_trace(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute a manual verification summary from trace events.

    Answers: Did the agentic loop run properly, call tools, evaluate, recover or complete cleanly?
    """
    if not events:
        return {
            "healthy": False,
            "completed": False,
            "paused_for_hitl": False,
            "total_events": 0,
            "max_iteration": 0,
            "agents_seen": [],
            "tool_call_count": 0,
            "evaluation_count": 0,
            "decisions": [],
            "error_count": 0,
            "errors": [],
            "issues": ["No trace events found for this session yet."],
        }

    agents_seen = sorted({e.get("agent", "") for e in events if e.get("agent")})
    iterations = sorted({e.get("iteration", 0) for e in events})
    errors = [e for e in events if e.get("status") == "error"]
    tool_calls = [e for e in events if e.get("event_type") == "tool_result"]
    evaluations = [e for e in events if e.get("event_type") == "evaluation"]
    decisions = [e for e in events if e.get("event_type") == "decision"]
    completed = any(e.get("event_type") == "workflow_completed" for e in events)
    paused = any(e.get("event_type") == "hitl_paused" for e in events)

    issues: list[str] = []
    if not completed and not paused:
        issues.append("Workflow has not recorded a completion or HITL pause event.")
    if len(errors) > 0:
        issues.append(f"Recorded {len(errors)} error event(s) during execution.")
    if not evaluations:
        issues.append("No evaluation_reflection events recorded.")

    return {
        "healthy": completed and len(errors) == 0,
        "completed": completed,
        "paused_for_hitl": paused,
        "total_events": len(events),
        "max_iteration": max(iterations) if iterations else 0,
        "agents_seen": agents_seen,
        "tool_call_count": len(tool_calls),
        "evaluation_count": len(evaluations),
        "decisions": [
            d.get("data", {}).get("action") or d.get("data", {}).get("decision")
            for d in decisions
        ],
        "error_count": len(errors),
        "errors": [
            {"iteration": e.get("iteration"), "agent": e.get("agent"), "message": e.get("message")}
            for e in errors
        ],
        "issues": issues,
    }
