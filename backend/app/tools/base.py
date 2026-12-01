"""Base tool abstraction with timeout and timing instrumentation."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any

from app.core.config import get_settings
from app.schemas.tools import ToolExecutionOutput


class BaseTool(ABC):
    name: str = "base_tool"
    description: str = ""
    requires_hitl: bool = False

    @abstractmethod
    async def _run(self, **kwargs: Any) -> ToolExecutionOutput:
        """Execute tool logic."""

    async def execute(self, **kwargs: Any) -> ToolExecutionOutput:
        settings = get_settings()
        start = time.perf_counter()
        try:
            result = await asyncio.wait_for(
                self._run(**kwargs),
                timeout=settings.tool_timeout_seconds,
            )
            result.duration_ms = int((time.perf_counter() - start) * 1000)
            return result
        except asyncio.TimeoutError:
            return ToolExecutionOutput(
                tool_name=self.name,
                success=False,
                error=f"Tool '{self.name}' timed out after {settings.tool_timeout_seconds}s.",
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
        except Exception as exc:
            return ToolExecutionOutput(
                tool_name=self.name,
                success=False,
                error=str(exc),
                duration_ms=int((time.perf_counter() - start) * 1000),
            )
