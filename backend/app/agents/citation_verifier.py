"""Citation Verification Agent: grounds claims against retrieved evidence without fabrication."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.schemas.agent import CitationCheck, VerificationReport
from app.services.event_bus import get_event_bus
from app.tools.citation_tool import CitationVerificationTool


async def citation_verification_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()

    evidence = state.get("evidence", [])
    sources = state.get("retrieved_documents", [])
    claims = [ev.get("claim", "") for ev in evidence if ev.get("claim")]

    tool = CitationVerificationTool()
    res = await tool.execute(claims=claims, sources=sources)
    raw_checks = res.metadata.get("checks", [])

    checks = [CitationCheck(**c) for c in raw_checks]
    verified_count = sum(1 for c in checks if c.verified)
    report = VerificationReport(
        total_claims=len(checks),
        verified_claims=verified_count,
        unverified_claims=len(checks) - verified_count,
        checks=checks,
    )

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="citation_verification",
        agent="citation_verifier",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Verified {verified_count}/{len(checks)} claims against {len(sources)} retrieved source(s).",
        data=report.model_dump(),
    )

    return {
        "verification_report": report.model_dump(),
        "citations": [c.model_dump() for c in checks],
    }
