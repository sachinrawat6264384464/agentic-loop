"""Unit tests for CLI trace inspection commands and audit output."""

from __future__ import annotations

import json
from typer.testing import CliRunner

from app.cli import app
from app.core.logging import ExecutionTraceLogger


def test_cli_logs_json_output_includes_audit_and_events() -> None:
    sid = "cli-audit-test-001"
    trace = ExecutionTraceLogger(sid)
    trace.log_event(event_type="workflow_started", agent="orchestrator", iteration=0, message="Started")
    trace.log_event(
        event_type="evaluation",
        agent="evaluation_reflection",
        iteration=1,
        message="Coverage=90%",
        data={"coverage_score": 90.0},
    )
    trace.log_event(
        event_type="decision",
        agent="decision_engine",
        iteration=1,
        message="Verify",
        data={"action": "verify_and_complete"},
    )
    trace.log_event(event_type="workflow_completed", agent="final_report", iteration=1, message="Done")

    runner = CliRunner()
    res = runner.invoke(app, ["logs", sid, "--json"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["session_id"] == sid
    assert payload["audit"]["healthy"] is True
    assert payload["audit"]["decisions"] == ["verify_and_complete"]
    assert len(payload["events"]) == 4
