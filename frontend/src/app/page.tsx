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

interface HealthResponse {
  status: string;
  llm: Record<string, unknown>;
  database_backend: string;
  qdrant_mode: string;
  tools_registered: string[];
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Research Dashboard</h2>
          <p className="text-sm text-slate-400">
            Monitor autonomous research runs, agentic loop logs, and system health.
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
          <div className="mt-3 grid gap-3 text-sm md:grid-cols-3">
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
              <span className="text-slate-400">Tools Active: </span>
              <span className="font-mono text-sky-300">{health.tools_registered.length}</span>
            </div>
          </div>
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
