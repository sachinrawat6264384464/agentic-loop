"""Local Ollama LLM provider using Ollama HTTP API."""

from __future__ import annotations

import httpx

from app.core.config import get_settings
from app.core.exceptions import LLMUnavailableError
from app.llm.base import BaseLLMProvider


class OllamaLLMProvider(BaseLLMProvider):
    provider_name = "ollama"

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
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
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.default_temperature if temperature is None else temperature,
                "num_predict": max_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"
        try:
            timeout_cfg = httpx.Timeout(float(self.timeout), connect=10.0)
            async with httpx.AsyncClient(timeout=timeout_cfg) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                return data.get("message", {}).get("content", "")
        except httpx.HTTPError as exc:
            detail = f"{type(exc).__name__}: {exc}".strip(": ")
            raise LLMUnavailableError(
                f"Ollama unavailable at {self.base_url} (model={self.model}): {detail}. "
                "Start Ollama and pull the model (e.g. `ollama pull qwen2.5:1.5b`), "
                "or switch LLM_PROVIDER in .env."
            ) from exc

    async def health_check(self) -> dict[str, object]:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name") for m in resp.json().get("models", [])]
                model_ready = any(
                    m == self.model or m.startswith(f"{self.model}:")
                    for m in models
                    if isinstance(m, str)
                )
                return {
                    "provider": "ollama",
                    "available": True,
                    "model_ready": model_ready,
                    "base_url": self.base_url,
                    "configured_model": self.model,
                    "installed_models": models,
                }
        except httpx.HTTPError as exc:
            return {
                "provider": "ollama",
                "available": False,
                "model_ready": False,
                "base_url": self.base_url,
                "configured_model": self.model,
                "error": str(exc),
            }
