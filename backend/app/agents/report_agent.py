"""Final Response Agent: synthesizes verified evidence and citations into final report."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.llm.factory import get_llm_provider
from app.prompts.report_prompt import REPORT_SYSTEM_PROMPT
from app.services.event_bus import get_event_bus
from app.tools.citation_tool import ReportGenerationTool


async def final_report_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()
    cfg = state.get("runtime_config", {})

    llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
    sources = state.get("retrieved_documents", [])
    observations = state.get("observations", [])
    citations = state.get("citations", [])
    verification = state.get("verification_report") or {}
    decision = state.get("decision") or {}
    unavailable_tasks = [t["title"] for t in state.get("task_plan", []) if t.get("status") == "unavailable"]

    findings_text = "\n".join(
        f"- [{o.get('task_id')}] {o.get('summary')} | Facts: {o.get('extracted_facts', [])[:3]}"
        for o in observations
    )
    verified_cits = [c for c in citations if c.get("verified")]
    unverified_cits = [c for c in citations if not c.get("verified")]

    user_prompt = (
        f"Research Goal: {state['raw_goal']}\n"
        f"Output Format: {state.get('output_format', 'markdown')}\n"
        f"Termination Reason: {decision.get('reason', 'Completed')}\n"
        f"Unavailable / Failed Subtasks: {unavailable_tasks}\n"
        f"Verification Summary: {verification.get('verified_claims', 0)}/{verification.get('total_claims', 0)} claims verified.\n"
        f"Observations:\n{findings_text[:3500]}\n\n"
        f"Verified Claims: {[c['claim'][:220] for c in verified_cits[:6]]}\n"
        f"Unverified Claims: {[c['claim'][:180] for c in unverified_cits[:4]]}\n"
        f"Available Sources: {[{'title': s.get('title'), 'url': s.get('url')} for s in sources[:8]]}"
    )

    try:
        body = await llm.generate_text(
            system_prompt=REPORT_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=500,
        )
    except Exception as exc:
        all_facts: list[str] = []
        seen_facts: set[str] = set()
        for o in observations:
            for fact in o.get("extracted_facts", []):
                norm = " ".join(str(fact).split())
                if norm and norm not in seen_facts:
                    seen_facts.add(norm)
                    all_facts.append(str(fact).strip())
        for c in verified_cits:
            norm = " ".join(str(c.get("claim", "")).split())
            if norm and norm not in seen_facts:
                seen_facts.add(norm)
                all_facts.append(str(c["claim"]).strip())
        facts_md = "\n".join(f"- {f}" for f in all_facts) or "- See retrieved sources below."
        body = (
            f"# Research Report: {state['raw_goal']}\n\n"
            f"## Executive Summary\n"
            f"Report synthesized from collected observations and retrieved findings (LLM narrative fallback: {exc}).\n\n"
            f"## Extracted Findings\n{facts_md}\n"
        )

    if unavailable_tasks:
        body += "\n\n## Unavailable / Unresolved Areas\n" + "\n".join(f"- {t}" for t in unavailable_tasks)

    report_tool = ReportGenerationTool()
    tool_res = await report_tool.execute(title=state["raw_goal"][:100], body=body, sources=sources)
    final_markdown = tool_res.raw_text

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="workflow_completed",
        agent="final_report",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Final report generated ({len(final_markdown)} chars, {len(sources)} sources).",
        data={"report_length": len(final_markdown), "source_count": len(sources)},
    )

    return {
        "final_report": final_markdown,
        "execution_status": "completed",
    }
