"""OpenAI-compatible cloud LLM provider (OpenAI, OpenRouter, Gemini OpenAI-compat)."""

from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.core.exceptions import LLMUnavailableError
from app.llm.base import BaseLLMProvider


class OpenAICompatProvider(BaseLLMProvider):
    provider_name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.base_url = (base_url or settings.openai_base_url).rstrip("/")
        self.model = model or settings.openai_model
        self.timeout = settings.llm_request_timeout
        self.default_temperature = settings.llm_temperature

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int = 2000,
        json_mode: bool = False,
    ) -> str:
        if not self.api_key:
            raise LLMUnavailableError(
                "OPENAI_API_KEY is not configured. Set it in .env or use LLM_PROVIDER=ollama."
            )
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.default_temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                return data["choices"][0]["message"]["content"]
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Cloud LLM request failed ({self.base_url}): {exc}") from exc

    async def health_check(self) -> dict[str, object]:
        return {
            "provider": self.provider_name,
            "available": bool(self.api_key),
            "base_url": self.base_url,
            "configured_model": self.model,
            "error": None if self.api_key else "OPENAI_API_KEY missing",
        }
