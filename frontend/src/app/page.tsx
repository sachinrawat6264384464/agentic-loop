"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, SessionSummary } from "@/lib/api";

interface SessionsResponse {
  summary: {
    total: number;
    completed: number;
    running: number;
    paused_hitl: number;
    failed: number;
  };
  sessions: SessionSummary[];
}

interface AgentInfo {
  step: number;
  id: string;
  name: string;
  stage: string;
  uses_llm: boolean;
  role: string;
  output: string;
  file: string;
}

interface ToolInfo {
  name: string;
  description: string;
  requires_hitl: boolean;
}

interface HealthResponse {
  status: string;
  llm: Record<string, unknown>;
  database_backend: string;
  qdrant_mode: string;
  tools_registered: string[];
  tools?: ToolInfo[];
  agent_count?: number;
  workflow_node_count?: number;
  agents?: AgentInfo[];
}

export default function DashboardPage() {
  const [data, setData] = useState<SessionsResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string>("");

  useEffect(() => {
    Promise.all([
      apiFetch<SessionsResponse>("/api/research"),
      apiFetch<HealthResponse>("/api/health"),
    ])
      .then(([s, h]) => {
        setData(s);
        setHealth(h);
      })
      .catch((e) => setError(e.message));
  }, []);

  const cards = [
    { label: "Total Tasks", value: data?.summary.total ?? 0, color: "text-white" },
    { label: "Completed", value: data?.summary.completed ?? 0, color: "text-emerald-400" },
    { label: "Running", value: data?.summary.running ?? 0, color: "text-sky-400" },
    { label: "Paused (HITL)", value: data?.summary.paused_hitl ?? 0, color: "text-amber-400" },
    { label: "Failed", value: data?.summary.failed ?? 0, color: "text-rose-400" },
  ];

  const stageColor = (stage: string) => {
    if (stage.includes("Loop")) return "bg-indigo-950/80 text-indigo-300 border-indigo-800/70";
    if (stage.includes("Routing")) return "bg-fuchsia-950/80 text-fuchsia-300 border-fuchsia-800/70";
    if (stage.includes("Safety")) return "bg-amber-950/80 text-amber-300 border-amber-800/70";
    if (stage.includes("Verification") || stage.includes("Synthesis"))
      return "bg-emerald-950/80 text-emerald-300 border-emerald-800/70";
    return "bg-sky-950/80 text-sky-300 border-sky-800/70";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Research Dashboard</h2>
          <p className="text-sm text-slate-400">
            Monitor autonomous research runs, all active agents, loop logs, and system health.
          </p>
        </div>
        <Link
          href="/research/new"
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-500"
        >
          + New Research Goal
        </Link>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-700/60 bg-rose-950/50 p-4 text-sm text-rose-200">
          Backend connection error: {error}. Start the FastAPI backend on port 8000.
        </div>
      )}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        {cards.map((c) => (
          <div key={c.label} className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
            <div className="text-xs uppercase tracking-wider text-slate-400">{c.label}</div>
            <div className={`mt-2 text-3xl font-bold ${c.color}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {health && (
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            System Diagnostics
          </h3>
          <div className="mt-3 grid gap-3 text-sm md:grid-cols-4">
            <div>
              <span className="text-slate-400">LLM Provider: </span>
              <span className="font-mono text-indigo-300">
                {String(health.llm?.provider || "unknown")} (available: {String(health.llm?.available)})
              </span>
            </div>
            <div>
              <span className="text-slate-400">Database: </span>
              <span className="font-mono text-emerald-300">{health.database_backend}</span>
            </div>
            <div>
              <span className="text-slate-400">Agents Used: </span>
              <span className="font-mono text-fuchsia-300">
                {health.agent_count ?? 9} Agents (+1 HITL Gate)
              </span>
            </div>
            <div>
              <span className="text-slate-400">Tools Active: </span>
              <span className="font-mono text-sky-300">{health.tools_registered.length}</span>
            </div>
          </div>
        </div>
      )}

      {/* Clear Agent Architecture & Role Breakdown */}
      {health?.agents && health.agents.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-200">
                Agents Used in the Agentic Loop ({health.agent_count ?? 9} Specialized Agents + 1 HITL Gate)
              </h3>
              <p className="mt-1 text-xs text-slate-400">
                Exact LangGraph workflow order: Goal → Plan → Tool Select → [HITL Gate] → Action → Observe → Evaluate → Decide (Loop / Re-plan) → Verify → Report
              </p>
            </div>
            <span className="rounded-full border border-indigo-700/70 bg-indigo-950/60 px-3 py-1 text-xs font-medium text-indigo-300">
              {health.workflow_node_count ?? health.agents.length} Workflow Nodes
            </span>
          </div>

          <div className="grid gap-3 md:grid-cols-2">
            {health.agents.map((ag) => (
              <div
                key={ag.id}
                className="rounded-lg border border-slate-800/90 bg-slate-900/60 p-4 flex flex-col justify-between gap-2"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-indigo-600/20 font-mono text-xs font-bold text-indigo-300">
                        {String(ag.step).padStart(2, "0")}
                      </span>
                      <span className="font-semibold text-white text-sm">{ag.name}</span>
                    </div>
                    <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${stageColor(ag.stage)}`}>
                      {ag.stage}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-300">{ag.role}</p>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2 text-[11px] text-slate-400">
                  <span>
                    Node: <code className="text-sky-300">{ag.id}</code> · Output:{" "}
                    <code className="text-emerald-300">{ag.output}</code>
                  </span>
                  <span className={ag.uses_llm ? "text-amber-300" : "text-slate-400"}>
                    {ag.uses_llm ? "LLM + Guardrails" : "Deterministic / Tool"}
                  </span>
                </div>
              </div>
            ))}
          </div>

          {health.tools && health.tools.length > 0 && (
            <div className="border-t border-slate-800 pt-4">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Registered Tools Used by Action Agent ({health.tools.length})
              </div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                {health.tools.map((t) => (
                  <div key={t.name} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-xs">
                    <div className="font-mono font-semibold text-sky-300">{t.name}</div>
                    <div className="mt-1 text-[11px] text-slate-400">{t.description}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
        <h3 className="mb-4 text-sm font-semibold uppercase tracking-wider text-slate-300">
          Recent Research Sessions
        </h3>
        <div className="space-y-3">
          {data?.sessions.slice(0, 10).map((s) => (
            <div
              key={s.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800/80 bg-slate-900/50 p-4"
            >
              <div>
                <div className="font-medium text-white">{s.title}</div>
                <div className="mt-1 text-xs text-slate-400">
                  ID: <span className="font-mono">{s.id}</span> · Iterations: {s.iteration_count} ·
                  Tools: {s.tool_call_count}
                </div>
              </div>
              <div className="flex items-center gap-3">
                <span className="rounded-full bg-slate-800 px-3 py-1 text-xs font-medium text-slate-200">
                  {s.status}
                </span>
                <Link
                  href={`/research/${s.id}`}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-indigo-300 hover:bg-slate-800"
                >
                  Live Loop & Logs
                </Link>
                {s.status === "completed" && (
                  <Link
                    href={`/reports/${s.id}`}
                    className="rounded-lg bg-emerald-700/80 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-600"
                  >
                    View Report
                  </Link>
                )}
              </div>
            </div>
          ))}
          {data && data.sessions.length === 0 && (
            <p className="text-sm text-slate-400">No research sessions yet. Start one above!</p>
          )}
        </div>
      </div>
    </div>
  );
}
