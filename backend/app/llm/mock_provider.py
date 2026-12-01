"""Deterministic mock LLM provider strictly for automated unit/integration tests."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel

from app.llm.base import BaseLLMProvider

T = TypeVar("T", bound=BaseModel)


class MockLLMProvider(BaseLLMProvider):
    """Test-only deterministic provider that drives realistic multi-iteration behavior."""

    provider_name = "mock"

    async def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int = 2000,
        json_mode: bool = False,
    ) -> str:
        if "Report Synthesis" in system_prompt or "Final Response Agent" in system_prompt:
            return (
                "# Research Report\n\n"
                "## Executive Summary\n"
                "This report synthesizes the retrieved evidence collected across iterative research tasks.\n\n"
                "## Findings\n"
                "- Evidence gathered and verified from the executed tools.\n\n"
                "## Comparison Table\n"
                "| Aspect | Summary |\n"
                "| --- | --- |\n"
                "| Architecture | Iterative planning, retrieval, evaluation, and verification |\n\n"
                "## Citations\n"
                "See verified source list below.\n"
            )
        return "Mock synthesis response based on provided evidence."

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float | None = None,
        retries: int = 2,
    ) -> T:
        name = schema.__name__
        if name == "GoalAnalysis":
            goal_line = user_prompt.splitlines()[0] if user_prompt else "Research topic"
            payload = {
                "goal": goal_line[:200],
                "topic": goal_line[:80],
                "requirements": ["Architecture overview", "Core components", "Framework comparison"],
                "constraints": ["Use verified sources only", "No fabricated citations"],
                "expected_output": "Structured markdown research report",
                "success_criteria": ["All requirements covered", "Claims linked to sources"],
                "clarification_needed": False,
                "clarification_questions": [],
            }
            return schema.model_validate(payload)

        if name == "TaskPlan":
            is_replan = "REPLAN" in user_prompt.upper()
            if is_replan:
                tasks = [
                    {
                        "task_id": "t_replan_1",
                        "title": "Compare frameworks and practical trade-offs",
                        "description": "Search for missing framework comparison evidence",
                        "assigned_tool": "hybrid_search",
                        "priority": 1,
                        "complexity": "medium",
                        "dependencies": [],
                        "status": "pending",
                        "retry_count": 0,
                        "query_hint": "framework comparison LangGraph CrewAI AutoGen",
                    }
                ]
            else:
                tasks = [
                    {
                        "task_id": "t1",
                        "title": "Research core architecture and workflow",
                        "description": "Gather foundational architecture details",
                        "assigned_tool": "web_search",
                        "priority": 1,
                        "complexity": "medium",
                        "dependencies": [],
                        "status": "pending",
                        "retry_count": 0,
                        "query_hint": "architecture workflow components",
                    },
                    {
                        "task_id": "t2",
                        "title": "Search uploaded knowledge base",
                        "description": "Retrieve relevant internal document evidence",
                        "assigned_tool": "hybrid_search",
                        "priority": 2,
                        "complexity": "medium",
                        "dependencies": [],
                        "status": "pending",
                        "retry_count": 0,
                        "query_hint": "architecture retrieval strategy",
                    },
                ]
            return schema.model_validate({"strategy_summary": "Iterative multi-source research plan", "tasks": tasks})

        if name == "ObservationExtraction":
            return schema.model_validate(
                {
                    "summary": "Extracted structured findings from retrieved sources.",
                    "extracted_facts": [
                        "Agentic loops combine planning, tool execution, observation, and reflection.",
                        "Hybrid retrieval fuses vector similarity with BM25 keyword scores.",
                    ],
                }
            )

        if name == "ObservationRecord":
            m = re.search(r"Task ID:\s*(\S+)", user_prompt)
            task_id = m.group(1) if m else "t1"
            urls = re.findall(r"https?://[^\s\)\"']+", user_prompt)
            return schema.model_validate(
                {
                    "task_id": task_id,
                    "tool_name": "web_search",
                    "success": True,
                    "summary": "Extracted structured findings from retrieved sources.",
                    "extracted_facts": [
                        "Agentic loops combine planning, tool execution, observation, and reflection.",
                        "Hybrid retrieval fuses vector similarity with BM25 keyword scores.",
                    ],
                    "source_urls": urls[:5],
                    "source_titles": ["Retrieved Source"] * min(len(urls), 5),
                    "error_message": None,
                }
            )

        if name == "EvaluationResult":
            pending_match = re.search(r"Pending tasks:\s*(\d+)", user_prompt)
            pending = int(pending_match.group(1)) if pending_match else 0
            iter_match = re.search(r"Iteration:\s*(\d+)", user_prompt)
            iteration = int(iter_match.group(1)) if iter_match else 1
            complete = pending == 0 and iteration >= 2
            payload = {
                "goal_complete": complete,
                "coverage_score": 88.0 if complete else 62.0,
                "relevance_score": 90.0,
                "source_quality_score": 84.0,
                "evidence_score": 82.0 if complete else 58.0,
                "missing_requirements": [] if complete else ["Framework comparison"],
                "unsupported_claims": [],
                "contradictions": [],
                "next_action": "Verify citations and synthesize report" if complete else "Execute remaining or replanned tasks",
                "reason": "Sufficient evidence gathered across iterations." if complete else "Additional evidence needed for full coverage.",
            }
            return schema.model_validate(payload)

        if name == "ToolSelection":
            m_task = re.search(r"Task ID:\s*(\S+)", user_prompt)
            m_tool = re.search(r"Suggested Tool:\s*(\S+)", user_prompt)
            m_query = re.search(r"Query Hint:\s*(.+)", user_prompt)
            task_id = m_task.group(1) if m_task else "t1"
            tool_name = m_tool.group(1) if m_tool else "web_search"
            query = m_query.group(1).strip() if m_query else "Agentic RAG research"
            if tool_name == "web_fetch":
                args = {"url": query}
            elif tool_name == "pdf_reader":
                args = {"file_path": query}
            elif tool_name in {"hybrid_search", "vector_search", "bm25_search", "document_search"}:
                args = {"query": query, "top_k": 5}
            else:
                args = {"query": query, "max_results": 5}
            return schema.model_validate(
                {
                    "task_id": task_id,
                    "tool_name": tool_name,
                    "arguments": args,
                    "rationale": f"Agent selected '{tool_name}' based on task context and permissions.",
                    "requires_hitl": False,
                    "hitl_reason": "",
                }
            )

        if name == "DecisionProposal":
            last_failed = "Last Tool Success: False" in user_prompt
            pending_m = re.search(r"Pending Tasks:\s*(\d+)", user_prompt)
            pending = int(pending_m.group(1)) if pending_m else 0
            goal_done = "Goal Complete Flag: True" in user_prompt
            missing_empty = "Missing Requirements: []" in user_prompt
            if last_failed and pending > 0:
                return schema.model_validate(
                    {
                        "action": "retry_or_rewrite",
                        "reason": "Previous tool failed; rewriting query for better retrieval.",
                        "rewritten_query": "Agentic RAG architecture framework comparison",
                        "reassigned_tool": None,
                    }
                )
            if pending > 0:
                return schema.model_validate(
                    {
                        "action": "continue_next_task",
                        "reason": f"{pending} pending task(s) remain in current plan.",
                        "rewritten_query": None,
                        "reassigned_tool": None,
                    }
                )
            if goal_done and missing_empty:
                return schema.model_validate(
                    {
                        "action": "verify_and_complete",
                        "reason": "All requirements satisfied; ready for citation verification.",
                        "rewritten_query": None,
                        "reassigned_tool": None,
                    }
                )
            return schema.model_validate(
                {
                    "action": "replan",
                    "reason": "Missing requirements remain; replanning targeted follow-up tasks.",
                    "rewritten_query": None,
                    "reassigned_tool": None,
                }
            )

        return schema.model_validate(json.loads("{}"))

    async def health_check(self) -> dict[str, object]:
        return {"provider": "mock", "available": True, "mode": "deterministic-test"}
