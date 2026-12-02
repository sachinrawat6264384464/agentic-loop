"""Observation Processing Agent: extracts structured facts and preserves source attribution."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.core.config import get_settings
from app.llm.factory import get_llm_provider
from app.prompts.observation_prompt import OBSERVATION_SYSTEM_PROMPT
from app.schemas.agent import ObservationExtraction, ObservationRecord
from app.services.event_bus import get_event_bus


async def observation_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()
    settings = get_settings()
    cfg = state.get("runtime_config", {})

    current_task = state.get("current_task")
    last_out = state.get("last_tool_output") or {}
    if not current_task:
        return {}

    items = last_out.get("items", [])
    success = bool(last_out.get("success", False))
    tool_name = last_out.get("tool_name", "unknown")

    task_plan = [dict(t) for t in state.get("task_plan", [])]
    completed_tasks = list(state.get("completed_tasks", []))
    observations = list(state.get("observations", []))
    evidence = list(state.get("evidence", []))
    retrieved_docs = list(state.get("retrieved_documents", []))

    if not success or not items:
        err_msg = last_out.get("error") or "Tool returned empty results."
        for t in task_plan:
            if t["task_id"] == current_task["task_id"]:
                t["retry_count"] = int(t.get("retry_count", 0)) + 1
                if t["retry_count"] > settings.max_retries_per_tool:
                    t["status"] = "unavailable"
        obs = ObservationRecord(
            task_id=current_task["task_id"],
            tool_name=tool_name,
            success=False,
            summary=f"No usable output retrieved: {err_msg}",
            error_message=err_msg,
        )
    else:
        llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
        evidence_text = "\n\n".join(
            f"Title: {it.get('title')}\nURL: {it.get('url')}\nSnippet: {str(it.get('snippet') or it.get('content'))[:550]}"
            for it in items[:3]
        )
        user_prompt = (
            f"Task ID: {current_task['task_id']}\n"
            f"Task Title: {current_task['title']}\n"
            f"Retrieved Evidence:\n{evidence_text}"
        )
        retrieved_urls = [it.get("url", "") for it in items if it.get("url")]
        retrieved_titles = [it.get("title", "") for it in items if it.get("title")]
        try:
            extracted = await llm.generate_structured(
                system_prompt=OBSERVATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema=ObservationExtraction,
                retries=0,
            )
            summary = extracted.summary or f"Extracted {len(extracted.extracted_facts)} fact(s) for {current_task['title']}."
            facts = [f for f in extracted.extracted_facts if isinstance(f, str) and f.strip()]
        except Exception:
            summary = f"Collected {len(items)} source snippet(s) for {current_task['title']}."
            facts = [str(it.get("snippet", ""))[:900] for it in items[:4] if it.get("snippet")]

        if not facts:
            facts = [str(it.get("snippet", ""))[:900] for it in items[:4] if it.get("snippet")]

        obs = ObservationRecord(
            task_id=current_task["task_id"],
            tool_name=tool_name,
            success=True,
            summary=summary,
            extracted_facts=facts,
            source_urls=retrieved_urls,
            source_titles=retrieved_titles,
        )

        for t in task_plan:
            if t["task_id"] == current_task["task_id"]:
                t["status"] = "completed"
                completed_tasks.append(t)

        seen_urls = {(d.get("url"), d.get("title")) for d in retrieved_docs}
        for it in items:
            key = (it.get("url"), it.get("title"))
            if key not in seen_urls:
                retrieved_docs.append(it)
                seen_urls.add(key)

        for fact in obs.extracted_facts:
            evidence.append(
                {
                    "task_id": current_task["task_id"],
                    "claim": fact,
                    "source_urls": retrieved_urls,
                    "source_titles": retrieved_titles,
                }
            )

    observations.append(obs.model_dump())
    pending_tasks = [t for t in task_plan if t.get("status") == "pending"]
    duration_ms = int((time.perf_counter() - start) * 1000)

    await bus.emit(
        session_id=session_id,
        event_type="observation_recorded",
        agent="observation_processing",
        iteration=iteration,
        status="ok" if obs.success else "warning",
        duration_ms=duration_ms,
        message=obs.summary,
        data=obs.model_dump(),
    )

    return {
        "task_plan": task_plan,
        "completed_tasks": completed_tasks,
        "pending_tasks": pending_tasks,
        "observations": observations,
        "retrieved_documents": retrieved_docs,
        "evidence": evidence,
    }
