"""Factory for instantiating the configured LLM provider."""

from __future__ import annotations

from app.core.config import get_settings
from app.llm.base import BaseLLMProvider
from app.llm.mock_provider import MockLLMProvider
from app.llm.ollama import OllamaLLMProvider
from app.llm.openai_compat import OpenAICompatProvider


def get_llm_provider(provider_override: str | None = None, model_override: str | None = None) -> BaseLLMProvider:
    settings = get_settings()
    provider = (provider_override or settings.llm_provider).lower()
    if provider == "mock":
        return MockLLMProvider()
    if provider == "ollama":
        return OllamaLLMProvider(model=model_override or settings.ollama_model)
    if provider in {"openai", "openrouter", "gemini_compat"}:
        return OpenAICompatProvider(model=model_override or settings.openai_model)
    raise ValueError(f"Unsupported LLM provider: {provider}")
