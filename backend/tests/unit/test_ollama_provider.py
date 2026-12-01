"""Tests for OllamaLLMProvider JSON mode, structured output, and model readiness."""

from __future__ import annotations

import json
import httpx
import pytest

from app.llm.ollama import OllamaLLMProvider
from app.schemas.agent import DecisionProposal


@pytest.mark.asyncio
async def test_ollama_provider_sends_json_format_and_parses_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]})
        if request.url.path == "/api/chat":
            body = json.loads(request.content.decode("utf-8"))
            captured_payloads.append(body)
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(
                            {
                                "action": "search_additional_evidence",
                                "reason": "Need stronger empirical benchmarks from primary sources.",
                                "rewritten_query": "Agentic RAG latency and accuracy benchmarks",
                                "reassigned_tool": "web_search",
                            }
                        ),
                    }
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    orig_async_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched_client)

    provider = OllamaLLMProvider(base_url="http://localhost:11434", model="llama3.1:8b")
    health = await provider.health_check()
    assert health["available"] is True
    assert health["model_ready"] is True

    decision = await provider.generate_structured(
        system_prompt="Decide next action.",
        user_prompt="Evidence is thin.",
        schema=DecisionProposal,
    )
    assert decision.action == "search_additional_evidence"
    assert captured_payloads[0]["format"] == "json"
    assert captured_payloads[0]["model"] == "llama3.1:8b"
