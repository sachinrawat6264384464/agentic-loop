"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { API_BASE, apiFetch, TraceEvent } from "@/lib/api";

interface SessionDetail {
  id: string;
  title: string;
  status: string;
  iteration_count: number;
  tool_call_count: number;
  error_message: string | null;
  pending_hitl: Record<string, unknown> | null;
  tasks: Array<{ task_key: string; title: string; assigned_tool: string; status: string; retry_count: number }>;
  evaluations: Array<{
    iteration: number;
    goal_complete: boolean;
    coverage_score: number;
    relevance_score: number;
    source_quality_score: number;
    evidence_score: number;
    missing_requirements: string[];
    reason: string;
  }>;
}

interface AuditResponse {
  audit: {
    healthy: boolean;
    completed: boolean;
    total_events: number;
    max_iteration: number;
    agents_seen: string[];
    tool_call_count: number;
    evaluation_count: number;
    decisions: string[];
    error_count: number;
    issues: string[];
  };
  events?: TraceEvent[];
}

export default function LiveExecutionPage() {
  const params = useParams<{ id: string }>();
  const sessionId = params.id;

  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [audit, setAudit] = useState<AuditResponse["audit"] | null>(null);
  const [hitlNote, setHitlNote] = useState("");
  const [copiedId, setCopiedId] = useState(false);

  async function refreshState(): Promise<SessionDetail> {
    const [d, l] = await Promise.all([
      apiFetch<SessionDetail>(`/api/research/${sessionId}`),
      apiFetch<AuditResponse>(`/api/logs/sessions/${sessionId}`),
    ]);
    setDetail(d);
    setAudit(l.audit);
    if (l.events?.length) {
      setEvents(l.events);
    }
    return d;
  }

  useEffect(() => {
    let cancelled = false;
    let source: EventSource | null = null;

    refreshState()
      .then((d) => {
        if (cancelled) return;
        if (d.status === "completed" || d.status === "failed") {
          return;
        }
        source = new EventSource(`${API_BASE}/api/research/${sessionId}/stream`);
        source.addEventListener("trace", (evt) => {
          if (cancelled) return;
          let isTerminal = false;
          let shouldRefresh = false;
          try {
            const parsed = JSON.parse((evt as MessageEvent).data) as TraceEvent;
            isTerminal =
              parsed.event_type === "workflow_completed" ||
              parsed.event_type === "workflow_failed";
            shouldRefresh =
              isTerminal ||
              parsed.event_type === "hitl_paused" ||
              parsed.event_type === "decision" ||
              parsed.event_type === "agent_completed";
            setEvents((prev) => {
              const exists = prev.some(
                (p) =>
                  p.timestamp === parsed.timestamp &&
                  p.event_type === parsed.event_type &&
                  p.agent === parsed.agent
              );
              return exists ? prev : [...prev, parsed];
            });
          } catch {
            // Ignore malformed SSE payload
          }
          if (isTerminal) {
            source?.close();
            refreshState().catch(() => {});
          } else if (shouldRefresh) {
            refreshState().catch(() => {});
          }
        });
      })
      .catch(() => {});

    return () => {
      cancelled = true;
      source?.close();
    };
  }, [sessionId]);

  async function sendHitl(decision: "approve" | "reject" | "modify" | "stop") {
    await apiFetch(`/api/research/${sessionId}/hitl`, {
      method: "POST",
      body: JSON.stringify({
        decision,
        note: hitlNote,
        modified_plan_instructions: hitlNote,
      }),
    });
    setHitlNote("");
    refreshState().catch(() => {});
  }

  const latestEvent = events[events.length - 1];
  const evals = detail?.evaluations ?? [];
  const latestEval = evals.length > 0 ? evals[evals.length - 1] : undefined;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs font-mono text-indigo-400">SESSION {sessionId}</div>
          <h2 className="text-2xl font-bold text-white">{detail?.title || "Live Agent Execution"}</h2>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => {
              navigator.clipboard?.writeText(sessionId).catch(() => {});
              setCopiedId(true);
              setTimeout(() => setCopiedId(false), 1500);
            }}
            className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            {copiedId ? "Copied ID ✓" : "Copy Session ID"}
          </button>
          <button
            onClick={() => refreshState()}
            className="rounded-lg border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            Refresh Audit
          </button>
          {detail?.status === "completed" && (
            <Link
              href={`/reports/${sessionId}`}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Open Final Report
            </Link>
          )}
        </div>
      </div>

      {/* Live Status Cards */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
          <div className="text-xs text-slate-400">Status</div>
          <div className="mt-1 text-lg font-bold text-white">{detail?.status || "loading"}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
          <div className="text-xs text-slate-400">Current Agent</div>
          <div className="mt-1 font-mono text-sm text-indigo-300">{latestEvent?.agent || "-"}</div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
          <div className="text-xs text-slate-400">Iteration / Tools</div>
          <div className="mt-1 text-lg font-bold text-sky-300">
            {detail?.iteration_count ?? 0} / {detail?.tool_call_count ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
          <div className="text-xs text-slate-400">Manual Log Health</div>
          <div className={`mt-1 text-lg font-bold ${audit?.healthy ? "text-emerald-400" : "text-amber-400"}`}>
            {audit?.healthy ? "HEALTHY" : `${audit?.error_count ?? 0} errors`}
          </div>
        </div>
      </div>

      {/* Error Banner */}
      {detail?.error_message && (
        <div className="rounded-xl border border-rose-700/70 bg-rose-950/40 p-4 text-sm text-rose-200 space-y-2">
          <div className="font-semibold text-rose-300">Execution Error</div>
          <div className="font-mono text-xs">{detail.error_message}</div>
          <div className="text-xs text-rose-300/90">
            Tip: Open{" "}
            <Link href="/settings" className="underline text-white">
              Settings
            </Link>{" "}
            to switch LLM Provider (e.g. Mock for testing or OpenAI-compatible free API), or start Ollama locally.
          </div>
        </div>
      )}

      {/* HITL Pause Banner */}
      {detail?.status === "paused_hitl" && (
        <div className="rounded-xl border border-amber-500/60 bg-amber-950/30 p-5 space-y-3">
          <h3 className="text-base font-bold text-amber-300">Human-in-the-Loop Approval Required</h3>
          <pre className="overflow-x-auto rounded bg-slate-950 p-3 text-xs text-slate-200">
            {JSON.stringify(detail.pending_hitl, null, 2)}
          </pre>
          <input
            type="text"
            value={hitlNote}
            onChange={(e) => setHitlNote(e.target.value)}
            placeholder="Optional approval note or modified plan instructions..."
            className="w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
          />
          <div className="flex flex-wrap gap-2">
            <button onClick={() => sendHitl("approve")} className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white">Approve</button>
            <button onClick={() => sendHitl("modify")} className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white">Modify Plan</button>
            <button onClick={() => sendHitl("reject")} className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white">Reject Tool</button>
            <button onClick={() => sendHitl("stop")} className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white">Stop & Report</button>
          </div>
        </div>
      )}

      {/* Task Plan + Evaluation Scores */}
      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">Task Plan</h3>
          <div className="space-y-2">
            {detail?.tasks.map((t) => (
              <div key={t.task_key} className="flex items-center justify-between rounded-lg bg-slate-900/70 p-3 text-xs">
                <div>
                  <div className="font-medium text-white">{t.title}</div>
                  <div className="text-slate-400">Tool: {t.assigned_tool} · Retries: {t.retry_count}</div>
                </div>
                <span className="rounded bg-slate-800 px-2 py-1 font-mono text-indigo-300">{t.status}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">Latest Evaluation & Audit</h3>
          {latestEval ? (
            <div className="space-y-2 text-sm">
              <div className="grid grid-cols-2 gap-2">
                <div>Coverage: <span className="font-bold text-emerald-400">{latestEval.coverage_score}%</span></div>
                <div>Relevance: <span className="font-bold text-sky-400">{latestEval.relevance_score}%</span></div>
                <div>Quality: <span className="font-bold text-indigo-400">{latestEval.source_quality_score}%</span></div>
                <div>Evidence: <span className="font-bold text-amber-400">{latestEval.evidence_score}%</span></div>
              </div>
              <p className="text-xs text-slate-300">{latestEval.reason}</p>
            </div>
          ) : (
            <p className="text-xs text-slate-400">Waiting for first evaluation...</p>
          )}
          {audit && (
            <div className="mt-4 border-t border-slate-800 pt-3 text-xs text-slate-400">
              <div>Agents seen: {(audit.agents_seen ?? []).join(", ") || "-"}</div>
              <div>Decisions: {(audit.decisions ?? []).filter(Boolean).join(" -> ") || "-"}</div>
              {(audit.issues ?? []).length > 0 && (
                <div className="mt-1 text-amber-300">Issues: {(audit.issues ?? []).join("; ")}</div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Live Structured Execution Logs */}
      <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
          Structured Agentic Loop Trace Logs (logs/executions/{sessionId}.jsonl)
        </h3>
        <div className="max-h-[420px] overflow-y-auto rounded-lg bg-slate-950 p-3 font-mono text-xs space-y-2">
          {events.map((ev, idx) => (
            <div key={idx} className="border-b border-slate-900 pb-2">
              <span className="text-slate-500">[{ev.timestamp}]</span>{" "}
              <span className="text-sky-400">iter={ev.iteration}</span>{" "}
              <span className="text-indigo-300">{ev.agent}</span>{" "}
              <span className="text-fuchsia-300">{ev.event_type}</span>{" "}
              <span className={ev.status === "error" ? "text-rose-400" : ev.status === "warning" ? "text-amber-400" : "text-emerald-400"}>
                ({ev.status})
              </span>
              {ev.duration_ms != null && <span className="text-slate-500"> {ev.duration_ms}ms</span>}
              <div className="mt-0.5 text-slate-200">{ev.message}</div>
            </div>
          ))}
          {events.length === 0 && <div className="text-slate-500">Waiting for trace events...</div>}
        </div>
      </div>
    </div>
  );
}
