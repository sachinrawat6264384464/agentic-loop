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
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            "You MUST respond with ONLY a valid JSON object matching this JSON schema:\n"
            f"{schema_json}"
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
