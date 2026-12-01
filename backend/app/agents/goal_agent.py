"""Goal Understanding Agent: structures the user request into requirements and criteria."""

from __future__ import annotations

import time
from typing import Any

from app.agents.state import ResearchState
from app.llm.factory import get_llm_provider
from app.prompts.goal_prompt import GOAL_SYSTEM_PROMPT
from app.schemas.agent import GoalAnalysis
from app.services.event_bus import get_event_bus


async def goal_understanding_node(state: ResearchState) -> dict[str, Any]:
    start = time.perf_counter()
    session_id = state["session_id"]
    iteration = state.get("iteration_count", 0)
    bus = get_event_bus()

    await bus.emit(
        session_id=session_id,
        event_type="agent_started",
        agent="goal_understanding",
        iteration=iteration,
        message="Analyzing research goal, constraints, and success criteria.",
    )

    cfg = state.get("runtime_config", {})
    llm = get_llm_provider(cfg.get("llm_provider"), cfg.get("llm_model"))
    user_prompt = (
        f"Research Goal: {state['raw_goal']}\n"
        f"Additional Instructions: {state.get('instructions') or 'None'}\n"
        f"Requested Output Format: {state.get('output_format', 'markdown')}"
    )

    try:
        analysis = await llm.generate_structured(
            system_prompt=GOAL_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            schema=GoalAnalysis,
        )
        analysis_dict = analysis.model_dump()
    except Exception as exc:
        # Preserve failure visibility while falling back cleanly only for structure parsing
        await bus.emit(
            session_id=session_id,
            event_type="agent_error",
            agent="goal_understanding",
            iteration=iteration,
            status="error",
            message=f"Goal analysis failed: {exc}",
        )
        raise

    duration_ms = int((time.perf_counter() - start) * 1000)
    await bus.emit(
        session_id=session_id,
        event_type="agent_completed",
        agent="goal_understanding",
        iteration=iteration,
        duration_ms=duration_ms,
        message=f"Extracted {len(analysis.requirements)} requirements for topic '{analysis.topic}'.",
        data=analysis_dict,
    )

    return {
        "goal_analysis": analysis_dict,
        "requirements": analysis.requirements,
        "constraints": analysis.constraints,
        "execution_status": "planning",
    }
