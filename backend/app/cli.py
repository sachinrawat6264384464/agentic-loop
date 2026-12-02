"""Command-line interface to run research goals, inspect live agentic loops, and audit logs."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.core.config import get_settings
from app.core.logging import audit_session_trace, configure_logging, read_session_trace
from app.db import repository as repo
from app.db.session import get_session_factory, init_db
from app.llm.factory import get_llm_provider
from app.rag.ingestion import ingest_document
from app.services.research_runner import build_initial_state, execute_research_session
from app.tools.registry import get_tool_registry

app = typer.Typer(help="Autonomous AI Research Agent CLI — run goals and manually verify execution logs.")
console = Console()


@app.command()
def doctor() -> None:
    """Verify environment, LLM availability, vector store, tools, and log directories."""
    configure_logging()
    settings = get_settings()

    async def _check() -> dict:
        await init_db()
        return await get_llm_provider().health_check()

    llm_info = asyncio.run(_check())
    table = Table(title="Autonomous Research Agent — System Health Check")
    table.add_column("Component", style="cyan")
    table.add_column("Status / Value", style="green")
    table.add_row("LLM Provider", f"{settings.llm_provider} -> {llm_info}")
    table.add_row("Database URL", settings.database_url)
    table.add_row("Checkpoint DB", str(settings.checkpoint_db_path))
    table.add_row("Qdrant Store", settings.qdrant_url or f"embedded:{settings.qdrant_path}")
    table.add_row("Log Directory", str(settings.log_dir))
    table.add_row("Registered Tools", ", ".join(get_tool_registry().list_names()))
    console.print(table)


@app.command()
def run(
    goal: str = typer.Argument(..., help="Natural-language research goal."),
    provider: str | None = typer.Option(None, help="Override LLM provider (ollama|openai|mock)."),
    max_iterations: int | None = typer.Option(None, help="Override max loop iterations."),
    no_web: bool = typer.Option(False, help="Disable web search/fetch."),
    no_hitl: bool = typer.Option(True, help="Disable interactive HITL pause in CLI run."),
) -> None:
    """Execute a research goal end-to-end and print live loop trace + log path."""
    configure_logging()
    settings = get_settings()

    async def _run() -> str:
        await init_db()
        factory = get_session_factory()
        async with factory() as db:
            user = await repo.ensure_default_user(db)
            cfg = {
                "llm_provider": provider or settings.llm_provider,
                "max_iterations": max_iterations or settings.max_iterations,
                "max_tool_calls": settings.max_tool_calls,
                "enable_hitl": not no_hitl,
                "use_web": not no_web,
                "use_rag": True,
            }
            session = await repo.create_research_session(
                db, user_id=user.id, raw_prompt=goal, config_snapshot=cfg
            )
            init_state = build_initial_state(
                session_id=session.id,
                user_id=user.id,
                raw_goal=goal,
                runtime_config=cfg,
            )
            result = await execute_research_session(session.id, initial_state=init_state)
            console.print(Panel(result.get("final_report", "No report generated."), title="Final Report"))
            return session.id

    session_id = asyncio.run(_run())
    console.print(f"\n[bold green]Session ID:[/bold green] {session_id}")
    console.print(f"[bold cyan]Inspect logs with:[/bold cyan] python -m app.cli logs {session_id}")


@app.command()
def ingest(file_path: Path = typer.Argument(..., exists=True, help="PDF, DOCX, TXT, or MD file to index.")) -> None:
    """Ingest a document into the local Qdrant + BM25 Hybrid RAG store."""
    configure_logging()
    info = ingest_document(file_path=file_path)
    console.print(Panel.fit(str(info), title="Document Indexed"))


@app.command("logs")
def inspect_logs(
    session_id: str = typer.Argument(..., help="Session UUID to inspect."),
    json_output: bool = typer.Option(False, "--json", help="Print raw JSON audit and events instead of tables."),
) -> None:
    """Manually inspect execution trace logs and verify agentic loop health."""
    import json

    events = read_session_trace(session_id)
    audit = audit_session_trace(events)

    if json_output:
        typer.echo(json.dumps({"session_id": session_id, "audit": audit, "events": events}, indent=2, default=str))
        return

    table = Table(title=f"Execution Trace — {session_id}")
    table.add_column("Iter", justify="right")
    table.add_column("Agent", style="cyan")
    table.add_column("Event", style="magenta")
    table.add_column("Status")
    table.add_column("ms", justify="right")
    table.add_column("Message")

    for ev in events:
        status = ev.get("status", "ok")
        style = "green" if status == "ok" else ("yellow" if status == "warning" else "red")
        table.add_row(
            str(ev.get("iteration", 0)),
            str(ev.get("agent", "")),
            str(ev.get("event_type", "")),
            f"[{style}]{status}[/{style}]",
            str(ev.get("duration_ms") or "-"),
            str(ev.get("message", ""))[:110],
        )

    console.print(table)
    console.print(Panel.fit(str(audit), title="Manual Verification Audit"))


@app.command("list-sessions")
def list_sessions_cmd() -> None:
    """List recorded research sessions and their log health."""

    async def _list() -> list:
        await init_db()
        factory = get_session_factory()
        async with factory() as db:
            return await repo.list_sessions(db, limit=25)

    rows = asyncio.run(_list())
    table = Table(title="Research Sessions")
    table.add_column("Session ID", style="cyan")
    table.add_column("Status")
    table.add_column("Iter")
    table.add_column("Tools")
    table.add_column("Title")
    for r in rows:
        table.add_row(r.id, r.status, str(r.iteration_count), str(r.tool_call_count), r.title[:60])
    console.print(table)


if __name__ == "__main__":
    app()
