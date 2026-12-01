"""Abstract base class and JSON extraction helper for LLM providers."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def extract_json_block(text: str) -> dict:
    """Extract a JSON object from raw LLM output (supports markdown code fences)."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _compact_schema_hint(schema: type[BaseModel]) -> str:
    """Produce a compact JSON field template that small local models follow reliably."""
    raw = schema.model_json_schema()
    props = raw.get("properties", {})
    required = set(raw.get("required", []))
    lines = []
    for name, info in props.items():
        t = info.get("type") or (
            " | ".join(x.get("type", "any") for x in info.get("anyOf", [])) or "any"
        )
        if "enum" in info:
            t = " | ".join(repr(v) for v in info["enum"])
        req_tag = "required" if name in required else "optional"
        lines.append(f'  "{name}": <{t}> ({req_tag})')
    return "{\n" + ",\n".join(lines) + "\n}"


class BaseLLMProvider(ABC):
    """Provider-independent async LLM interface."""

    provider_name: str = "base"

    @abstractmethod
    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int = 2000,
        json_mode: bool = False,
    ) -> str:
        """Generate free-form text (or JSON when json_mode=True)."""

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float | None = None,
        retries: int = 2,
    ) -> T:
        """Generate JSON conforming to a Pydantic schema with retry on parse failure."""
        schema_hint = _compact_schema_hint(schema)
        augmented_system = (
            f"{system_prompt}\n\n"
            f"Respond with ONLY a valid JSON object for {schema.__name__} using these exact keys:\n"
            f"{schema_hint}"
        )
        last_error = ""
        current_prompt = user_prompt
        for attempt in range(retries + 1):
            raw = await self.generate_text(
                system_prompt=augmented_system,
                user_prompt=current_prompt,
                temperature=temperature,
                json_mode=True,
            )
            try:
                parsed = extract_json_block(raw)
                return schema.model_validate(parsed)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = str(exc)
                current_prompt = (
                    f"{user_prompt}\n\n"
                    f"Previous output failed validation ({last_error}). "
                    "Return ONLY valid JSON matching the schema."
                )
        raise ValueError(f"Failed to produce valid {schema.__name__} after {retries + 1} attempts: {last_error}")

    @abstractmethod
    async def health_check(self) -> dict[str, object]:
        """Check provider connectivity and available models."""
