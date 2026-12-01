"""Action / Execution Agent: invokes the selected tool with retry + exponential backoff."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from app.agents.state import ResearchState
from app.core.config import get_settings
from app.services.event_bus import get_event_bus
from app.tools.registry import get_tool_registry


async def action_execution_node(state: ResearchState) -> dict[str, Any]:
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 1)
    bus = get_event_bus()
    settings = get_settings()
    registry = get_tool_registry()

    selection = state.get("selected_tool")
    current_task = state.get("current_task")
    if not selection or not current_task:
        return {"last_tool_output": None}

    tool_name = selection["tool_name"]
    arguments = selection.get("arguments", {})
    tool = registry.get(tool_name)
    if tool is None:
        err = f"Tool '{tool_name}' is not registered."
        await bus.emit(
            session_id=session_id,
            event_type="tool_result",
            agent="action_execution",
            iteration=iteration,
            status="error",
            message=err,
            data={"tool_name": tool_name, "arguments": arguments},
        )
        return {
            "last_tool_output": {"tool_name": tool_name, "success": False, "items": [], "error": err},
            "errors": state.get("errors", []) + [err],
        }

    max_retries = settings.max_retries_per_tool
    output_dict: dict[str, Any] = {}
    tool_call_count = state.get("tool_call_count", 0)

    for attempt in range(max_retries + 1):
        tool_call_count += 1
        result = await tool.execute(**arguments)
        output_dict = result.model_dump()
        if result.success:
            break
        if attempt < max_retries:
            backoff = 0.4 * (2**attempt)
            await bus.emit(
                session_id=session_id,
                event_type="tool_retry",
                agent="action_execution",
                iteration=iteration,
                status="warning",
                message=f"Tool '{tool_name}' failed ({result.error}); retrying in {backoff:.1f}s.",
                data={"attempt": attempt + 1, "tool_name": tool_name},
            )
            await asyncio.sleep(backoff)

    # Fallback: if hybrid_search had no local uploaded docs, automatically try web_search when permitted
    cfg = state.get("runtime_config", {})
    if (
        not output_dict.get("success")
        and tool_name in {"hybrid_search", "vector_search", "bm25_search", "document_search"}
        and cfg.get("use_web", True)
    ):
        web_tool = registry.get("web_search")
        if web_tool is not None:
            fallback_query = str(arguments.get("query", state["raw_goal"]))
            tool_call_count += 1
            web_res = await web_tool.execute(query=fallback_query, max_results=5)
            if web_res.success:
                output_dict = web_res.model_dump()
                tool_name = "web_search"
                await bus.emit(
                    session_id=session_id,
                    event_type="tool_fallback",
                    agent="action_execution",
                    iteration=iteration,
                    message="Knowledge base had no matches; fell back to web_search successfully.",
                    data={"query": fallback_query, "items": len(web_res.items)},
                )

    await bus.emit(
        session_id=session_id,
        event_type="tool_result",
        agent="action_execution",
        iteration=iteration,
        status="ok" if output_dict.get("success") else "error",
        duration_ms=output_dict.get("duration_ms", 0),
        message=(
            f"Tool '{tool_name}' returned {len(output_dict.get('items', []))} item(s)."
            if output_dict.get("success")
            else f"Tool '{tool_name}' failed: {output_dict.get('error')}"
        ),
        data={
            "tool_name": tool_name,
            "arguments": arguments,
            "item_count": len(output_dict.get("items", [])),
            "error": output_dict.get("error"),
        },
    )

    tool_calls = list(state.get("tool_calls", []))
    tool_calls.append(
        {
            "iteration": iteration,
            "task_id": current_task["task_id"],
            "tool_name": tool_name,
            "arguments": arguments,
            "success": output_dict.get("success", False),
            "duration_ms": output_dict.get("duration_ms", 0),
            "error": output_dict.get("error"),
        }
    )

    return {
        "last_tool_output": output_dict,
        "tool_calls": tool_calls,
        "tool_call_count": tool_call_count,
    }
