"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { API_BASE, apiFetch } from "@/lib/api";

interface ReportData {
  id: string;
  title: string;
  status: string;
  error_message: string | null;
  iteration_count: number;
  tool_call_count: number;
  goal: {
    raw_prompt: string;
    primary_goal: string;
  } | null;
  evaluations: Array<{
    iteration: number;
    goal_complete: boolean;
    coverage_score: number;
    evidence_score: number;
    decision: string;
    reason: string;
  }>;
  tool_executions: Array<{
    task_key: string;
    iteration: number;
    tool_name: string;
    arguments: Record<string, unknown>;
    status: string;
    duration_ms: number;
    error_message: string | null;
  }>;
  observations: Array<{
    task_key: string;
    tool_name: string;
    summary: string;
    extracted_facts: string[];
  }>;
  report: {
    format: string;
    markdown_content: string;
    verification_summary: {
      total_claims?: number;
      verified_claims?: number;
      unverified_claims?: number;
    };
  } | null;
  citations: Array<{
    claim: string;
    source_url: string;
    source_title: string;
    verified: boolean;
    confidence: number;
    note: string;
  }>;
}

export default function ReportPage() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<ReportData | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState("");

  useEffect(() => {
    setLoading(true);
    setFetchError("");
    apiFetch<ReportData>(`/api/research/${params.id}`)
      .then((res) => setData(res))
      .catch((err: unknown) => {
        setFetchError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => setLoading(false));
  }, [params.id]);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">{data?.title || "Research Report"}</h2>
          <p className="text-xs text-slate-400">
            Status: <span className="font-semibold text-slate-200">{data?.status || (loading ? "loading..." : "unknown")}</span> ·
            Loops: {data?.iteration_count ?? 0} · Tool Queries: {data?.tool_call_count ?? 0} · Verified Claims:{" "}
            {data?.report?.verification_summary?.verified_claims ?? 0} /{" "}
            {data?.report?.verification_summary?.total_claims ?? 0}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/"
            className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
          >
            Dashboard
          </Link>
          <Link
            href={`/research/${params.id}`}
            className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
          >
            Inspect Trace Logs
          </Link>
          {data?.report && (
            <a
              href={`${API_BASE}/api/research/${params.id}/report/download`}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
            >
              Download Markdown
            </a>
          )}
        </div>
      </div>

      {data?.goal?.raw_prompt && (
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-4">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            User Question
          </div>
          <div className="mt-1 text-sm text-slate-100">{data.goal.raw_prompt}</div>
        </div>
      )}

      <article className="prose prose-invert max-w-none rounded-xl border border-slate-800 bg-[#0d1321] p-6">
        {loading ? (
          <p className="text-sm text-slate-400">Loading report and iteration findings from database...</p>
        ) : fetchError ? (
          <div className="space-y-2 text-sm text-rose-300">
            <p className="font-semibold">Could not load report from backend API:</p>
            <p className="font-mono text-xs">{fetchError}</p>
          </div>
        ) : data?.report ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.report.markdown_content}</ReactMarkdown>
        ) : data?.status === "failed" || data?.error_message ? (
          <div className="space-y-3 not-prose">
            <div className="rounded-lg border border-rose-700/60 bg-rose-950/50 p-4 text-sm text-rose-200">
              <div className="font-semibold text-rose-100">
                Report was not generated because the research session failed
              </div>
              <div className="mt-1 text-xs font-mono text-rose-300">
                {data?.error_message || "Session terminated before Report Writer executed."}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link
                href="/settings"
                className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                Check LLM Settings
              </Link>
              <Link
                href={`/research/${params.id}`}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
              >
                Open Error Trace
              </Link>
            </div>
          </div>
        ) : (
          <p className="text-sm text-slate-400">
            Report not yet generated (current status: {data?.status || "pending"}). Inspect the live trace logs while the agent loop finishes.
          </p>
        )}
      </article>

      {data && (data.tool_executions?.length > 0 || data.evaluations?.length > 0) && (
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5 space-y-3">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            Loop Execution &amp; Query/Answer Trace ({data.iteration_count} iteration{data.iteration_count === 1 ? "" : "s"})
          </h3>
          <div className="space-y-2 text-xs">
            {(data.tool_executions ?? []).map((te, idx) => {
              const ob = (data.observations ?? []).find((o) => o.task_key === te.task_key);
              const q =
                (te.arguments?.query as string | undefined) ||
                (te.arguments?.expression as string | undefined) ||
                te.task_key;
              return (
                <div key={`${te.task_key}-${idx}`} className="rounded-lg bg-slate-900/70 p-3 space-y-1">
                  <div className="flex items-center justify-between text-slate-300">
                    <span className="font-semibold">
                      Iter #{te.iteration} · <span className="text-indigo-400">{te.tool_name}</span>: {q}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">
                      {te.status} · {te.duration_ms}ms
                    </span>
                  </div>
                  {ob?.summary && <div className="text-slate-200">{ob.summary}</div>}
                  {te.error_message && <div className="text-rose-400">Error: {te.error_message}</div>}
                </div>
              );
            })}
            {(data.evaluations ?? []).map((ev, idx) => (
              <div key={`ev-${idx}`} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-slate-300">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-100">
                    Evaluation Iter #{ev.iteration} · Decision: {ev.decision || "continue"}
                  </span>
                  <span className="text-[11px] text-emerald-400">
                    Coverage {Math.round(ev.coverage_score)}% · Evidence {Math.round(ev.evidence_score)}%
                    {ev.goal_complete ? " · Answer Found ✓" : ""}
                  </span>
                </div>
                {ev.reason && <div className="mt-1 text-slate-400">{ev.reason}</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {data && data.citations.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#0d1321] p-5">
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
            Citation Verification Ledger
          </h3>
          <div className="space-y-2 text-xs">
            {data.citations.map((c, idx) => (
              <div key={idx} className="rounded-lg bg-slate-900/70 p-3">
                <div className="flex items-center justify-between">
                  <span className={c.verified ? "text-emerald-400 font-semibold" : "text-amber-400 font-semibold"}>
                    {c.verified ? "VERIFIED" : "UNVERIFIED"} (conf: {c.confidence})
                  </span>
                  {c.source_url && (
                    <a href={c.source_url} target="_blank" rel="noreferrer" className="text-indigo-400 underline">
                      {c.source_title || c.source_url}
                    </a>
                  )}
                </div>
                <div className="mt-1 text-slate-200">{c.claim}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
