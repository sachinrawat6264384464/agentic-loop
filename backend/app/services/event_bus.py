"""In-process pub/sub event bus coupled with persistent JSONL trace logging."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from app.core.logging import ExecutionTraceLogger


class SessionEventBus:
    """Broadcasts structured agentic loop events to live SSE/WS subscribers and JSONL logs."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)

    def subscribe(self, session_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[session_id].append(q)
        return q

    def unsubscribe(self, session_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        if session_id in self._subscribers and q in self._subscribers[session_id]:
            self._subscribers[session_id].remove(q)

    async def emit(
        self,
        *,
        session_id: str,
        event_type: str,
        agent: str,
        iteration: int,
        status: str = "ok",
        message: str = "",
        data: dict[str, Any] | None = None,
        duration_ms: int | None = None,
    ) -> dict[str, Any]:
        trace = ExecutionTraceLogger(session_id)
        record = trace.log_event(
            event_type=event_type,
            agent=agent,
            iteration=iteration,
            status=status,
            message=message,
            data=data,
            duration_ms=duration_ms,
        )
        for q in list(self._subscribers.get(session_id, [])):
            await q.put(record)
        return record


_event_bus = SessionEventBus()


def get_event_bus() -> SessionEventBus:
    return _event_bus
