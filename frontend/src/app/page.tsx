"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import AgentCommandCenter3D, {
  AgentMeta,
  AgentRuntimeState,
  FloatingCallout,
} from "@/components/AgentCommandCenter3D";
import { API_BASE, apiFetch, SessionSummary, TraceEvent } from "@/lib/api";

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
  agent_count?: number;
  workflow_node_count?: number;
  agents?: AgentMeta[];
}

interface DocumentsResponse {
  documents: Array<{ id: string; filename: string; chunk_count: number }>;
}

interface AuditResponse {
  audit: {
    healthy: boolean;
    completed: boolean;
    paused_for_hitl: boolean;
    total_events: number;
    max_iteration: number;
    agents_seen: string[];
    decisions: string[];
    error_count: number;
  };
  events: TraceEvent[];
}

interface SessionDetail {
  id: string;
  title: string;
  status: string;
  iteration_count: number;
  tool_call_count: number;
  error_message: string | null;
  pending_hitl: Record<string, unknown> | null;
  goal: {
    raw_prompt: string;
    primary_goal: string;
    topic: string;
    requirements: string[];
    expected_output: string;
  } | null;
  tasks: Array<{
    task_key: string;
    title: string;
    assigned_tool: string;
    status: string;
  }>;
  evaluations: Array<{
    iteration: number;
    goal_complete?: boolean;
    coverage_score: number;
    relevance_score: number;
    source_quality_score: number;
    evidence_score: number;
    decision?: string;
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
    source_urls: string[];
  }>;
  agent_executions: Array<{
    iteration: number;
    agent_name: string;
    status: string;
    duration_ms: number;
    output_summary: string;
  }>;
}

function buildSparklinePoints(values: number[], w = 260, h = 54): string {
  const pts = values.length > 1 ? values : [0, values[0] ?? 10, (values[0] ?? 10) * 0.6];
  const max = Math.max(...pts, 1);
  return pts
    .map((v, i) => {
      const x = (i / Math.max(pts.length - 1, 1)) * w;
      const y = h - (v / max) * (h - 10) - 4;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export default function DashboardPage() {
  const [sessionsData, setSessionsData] = useState<SessionsResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [docsData, setDocsData] = useState<DocumentsResponse | null>(null);

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [sessionDetail, setSessionDetail] = useState<SessionDetail | null>(null);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [audit, setAudit] = useState<AuditResponse["audit"] | null>(null);

  const [selectedAgentId, setSelectedAgentId] = useState<string | null>("decision_engine");
  const [quickGoal, setQuickGoal] = useState("");
  const [launching, setLaunching] = useState(false);
  const [showLauncher, setShowLauncher] = useState(false);
  const [error, setError] = useState("");

  // Replay Flow State
  const [isReplaying, setIsReplaying] = useState(false);
  const [replayIndex, setReplayIndex] = useState(0);

  async function loadOverview() {
    const [s, h, d] = await Promise.all([
      apiFetch<SessionsResponse>("/api/research"),
      apiFetch<HealthResponse>("/api/health"),
      apiFetch<DocumentsResponse>("/api/documents").catch(() => ({ documents: [] })),
    ]);
    setSessionsData(s);
    setHealth(h);
    setDocsData(d);
    if (s.sessions.length === 0) {
      setActiveSessionId(null);
      setSessionDetail(null);
      setEvents([]);
      setAudit(null);
      return;
    }
    if (!activeSessionId || !s.sessions.some((x) => x.id === activeSessionId)) {
      const preferred =
        s.sessions.find((x) => x.status === "running" || x.status === "paused_hitl") ||
        s.sessions.find((x) => x.status === "completed") ||
        s.sessions[0];
      setActiveSessionId(preferred.id);
    }
  }

  async function loadSessionTrace(sid: string) {
    const [detail, logs] = await Promise.all([
      apiFetch<SessionDetail>(`/api/research/${sid}`),
      apiFetch<AuditResponse>(`/api/logs/sessions/${sid}`),
    ]);
    setSessionDetail(detail);
    setAudit(logs.audit);
    setEvents(logs.events ?? []);
  }

  useEffect(() => {
    loadOverview().catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setSelectedAgentId(null);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const activeSessionStatus = useMemo(
    () => sessionsData?.sessions.find((s) => s.id === activeSessionId)?.status ?? null,
    [sessionsData, activeSessionId]
  );

  useEffect(() => {
    if (!activeSessionId) return;
    setIsReplaying(false);
    setReplayIndex(0);
    loadSessionTrace(activeSessionId).catch(() => {});

    // Terminal sessions do not need a live SSE stream; avoids EventSource auto-reconnect storms.
    if (activeSessionStatus === "completed" || activeSessionStatus === "failed") {
      return;
    }

    let closed = false;
    const source = new EventSource(`${API_BASE}/api/research/${activeSessionId}/stream`);
    source.addEventListener("trace", (evt) => {
      if (closed) return;
      let isTerminal = false;
      let shouldRefresh = false;
      try {
        const parsed = JSON.parse((evt as MessageEvent).data) as TraceEvent;
        isTerminal =
          parsed.event_type === "workflow_completed" || parsed.event_type === "workflow_failed";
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
        closed = true;
        source.close();
        loadSessionTrace(activeSessionId).catch(() => {});
        loadOverview().catch(() => {});
      } else if (shouldRefresh) {
        loadSessionTrace(activeSessionId).catch(() => {});
      }
    });
    return () => {
      closed = true;
      source.close();
    };
  }, [activeSessionId, activeSessionStatus]);

  const agents = health?.agents ?? [];

  // Build replay sequence from real trace events (skipping orchestrator) or fallback to 10-step flow
  const replaySteps = useMemo(() => {
    const agentEvents = events.filter((e) => agents.some((a) => a.id === e.agent));
    if (agentEvents.length > 0) {
      return agentEvents.map((e) => ({
        agentId: e.agent,
        caption: `Iter ${e.iteration} · [${e.agent}] ${e.message}`,
      }));
    }
    return agents.map((a) => ({
      agentId: a.id,
      caption: `Stage ${a.step}/${agents.length} · ${a.name}: ${a.role}`,
    }));
  }, [events, agents]);

  useEffect(() => {
    if (!isReplaying || replaySteps.length === 0) return;
    const step = replaySteps[replayIndex % replaySteps.length];
    if (step) setSelectedAgentId(step.agentId);

    const timer = setInterval(() => {
      setReplayIndex((idx) => {
        const next = idx + 1;
        if (next >= replaySteps.length) {
          setIsReplaying(false);
          return 0;
        }
        return next;
      });
    }, 1350);
    return () => clearInterval(timer);
  }, [isReplaying, replayIndex, replaySteps]);

  async function launchResearch(goalText: string) {
    if (!goalText.trim()) return;
    setLaunching(true);
    setError("");
    try {
      const res = await apiFetch<{ session_id: string }>("/api/research", {
        method: "POST",
        body: JSON.stringify({
          goal: goalText.trim(),
          output_format: "markdown",
          use_web: true,
          use_rag: true,
          enable_hitl: false,
        }),
      });
      setQuickGoal("");
      setShowLauncher(false);
      setActiveSessionId(res.session_id);
      await loadOverview();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLaunching(false);
    }
  }

  async function sendHitl(decision: "approve" | "reject" | "stop") {
    if (!activeSessionId) return;
    await apiFetch(`/api/research/${activeSessionId}/hitl`, {
      method: "POST",
      body: JSON.stringify({ decision, note: "Actioned from 3D Dashboard" }),
    });
    await loadSessionTrace(activeSessionId);
  }

  const { runtimeByAgent, activeAgentId, flowSourceId, flowTargetId } = useMemo(() => {
    const map: Record<string, AgentRuntimeState> = {};
    for (const ag of agents) {
      map[ag.id] = { status: "idle", lastMessage: ag.role, eventCount: 0, avgLatencyMs: 0 };
    }
    const latencies: Record<string, number[]> = {};
    let prevAgent: string | null = null;
    let latestActive: string | null = null;

    const visibleEvents = isReplaying ? events.slice(0, Math.max(1, replayIndex + 1)) : events;

    for (const ev of visibleEvents) {
      const aid = ev.agent;
      if (!aid || !map[aid]) continue;
      map[aid].eventCount += 1;
      map[aid].lastMessage = ev.message || map[aid].lastMessage;
      if (typeof ev.duration_ms === "number") {
        latencies[aid] = latencies[aid] || [];
        latencies[aid].push(ev.duration_ms);
      }
      if (ev.status === "error") {
        map[aid].status = "error";
      } else if (ev.event_type === "hitl_paused") {
        map[aid].status = "paused";
      } else if (ev.event_type === "agent_started") {
        map[aid].status = "working";
      } else {
        map[aid].status = "done";
      }
      if (aid !== latestActive) {
        prevAgent = latestActive;
        latestActive = aid;
      }
    }

    for (const [aid, arr] of Object.entries(latencies)) {
      if (arr.length > 0) {
        map[aid].avgLatencyMs = Math.round(arr.reduce((a, b) => a + b, 0) / arr.length);
      }
    }

    if (isReplaying && replaySteps.length > 0) {
      const currStep = replaySteps[replayIndex % replaySteps.length];
      const prevStep = replayIndex > 0 ? replaySteps[(replayIndex - 1) % replaySteps.length] : null;
      if (currStep && map[currStep.agentId]) {
        map[currStep.agentId].status = "working";
      }
      return {
        runtimeByAgent: map,
        activeAgentId: currStep?.agentId || null,
        flowSourceId: prevStep?.agentId || null,
        flowTargetId: currStep?.agentId || null,
      };
    }

    const isRunning = sessionDetail?.status === "running";
    if (!isRunning && latestActive && map[latestActive]?.status === "working") {
      map[latestActive].status = "done";
    }

    return {
      runtimeByAgent: map,
      activeAgentId: isRunning ? latestActive : null,
      flowSourceId: isRunning ? prevAgent : null,
      flowTargetId: isRunning ? latestActive : null,
    };
  }, [agents, events, sessionDetail?.status, isReplaying, replayIndex, replaySteps]);

  const ragStats = useMemo(() => {
    const docs = docsData?.documents ?? [];
    return {
      docs: docs.length,
      chunks: docs.reduce((acc, d) => acc + (d.chunk_count || 0), 0),
    };
  }, [docsData]);

  const brainStats = useMemo(() => {
    const evals = sessionDetail?.evaluations ?? [];
    const last = evals.length > 0 ? evals[evals.length - 1] : null;
    return {
      coverage: Math.round(last?.coverage_score ?? 0),
      evidence: Math.round(last?.evidence_score ?? 0),
      iteration: sessionDetail?.iteration_count ?? 0,
    };
  }, [sessionDetail]);

  const loopBreakdown = useMemo(() => {
    const toolExecs = sessionDetail?.tool_executions ?? [];
    const observations = sessionDetail?.observations ?? [];
    const evaluations = sessionDetail?.evaluations ?? [];
    const tasksByKey = new Map((sessionDetail?.tasks ?? []).map((t) => [t.task_key, t]));
    const obsByTask = new Map<string, (typeof observations)[number]>();
    for (const ob of observations) {
      obsByTask.set(ob.task_key, ob);
    }

    const iterSet = new Set<number>();
    toolExecs.forEach((te) => iterSet.add(te.iteration || 1));
    evaluations.forEach((ev) => iterSet.add(ev.iteration || 1));
    const iterations = Array.from(iterSet).sort((a, b) => a - b);

    const rows = iterations.map((iterNum) => {
      const execs = toolExecs.filter((te) => (te.iteration || 1) === iterNum);
      const evalRec = evaluations.find((ev) => (ev.iteration || 1) === iterNum) ?? null;
      const items = execs.map((te) => {
        const ob = obsByTask.get(te.task_key);
        const taskMeta = tasksByKey.get(te.task_key);
        const rawQuery =
          (te.arguments?.query as string | undefined) ||
          (te.arguments?.expression as string | undefined) ||
          (te.arguments?.url as string | undefined) ||
          taskMeta?.title ||
          te.tool_name;
        return {
          taskKey: te.task_key,
          toolName: te.tool_name,
          query: rawQuery,
          status: te.status,
          durationMs: te.duration_ms,
          errorMessage: te.error_message,
          answerSummary: ob?.summary || "",
          extractedFacts: ob?.extracted_facts ?? [],
          sourceUrls: ob?.source_urls ?? [],
        };
      });
      const answerFound = Boolean(
        evalRec && (evalRec.goal_complete || evalRec.decision === "finish_and_synthesize")
      );
      return {
        iteration: iterNum,
        items,
        evaluation: evalRec,
        answerFound,
      };
    });

    const foundAt = rows.find((r) => r.answerFound)?.iteration ?? null;
    return { rows, foundAt };
  }, [sessionDetail]);

  const callouts: FloatingCallout[] = useMemo(() => {
    const list: FloatingCallout[] = [];
    if (sessionDetail?.status === "paused_hitl") {
      list.push({
        agentId: "human_approval_gate",
        agentLabel: "HITL Gate",
        text: "Approval required before external fetch",
        actionLabel: "Decide",
        onAction: () => setSelectedAgentId("human_approval_gate"),
      });
    } else if (sessionDetail?.status === "failed" && sessionDetail.error_message) {
      list.push({
        agentId: "goal_understanding",
        agentLabel: "Goal Agent",
        text: sessionDetail.error_message.slice(0, 55),
        actionLabel: "Inspect",
        onAction: () => setSelectedAgentId("goal_understanding"),
      });
    } else {
      const lastDecision = [...events].reverse().find((e) => e.event_type === "decision");
      if (lastDecision) {
        list.push({
          agentId: "decision_engine",
          agentLabel: "Director",
          text: lastDecision.message,
          actionLabel: "Review",
          onAction: () => setSelectedAgentId("decision_engine"),
        });
      }
    }
    return list;
  }, [sessionDetail, events]);

  const selectedAgentMeta = agents.find((a) => a.id === selectedAgentId) || agents[0] || null;
  const selectedAgentEvents = useMemo(
    () => events.filter((e) => e.agent === selectedAgentMeta?.id),
    [events, selectedAgentMeta?.id]
  );
  const selectedSparkline = buildSparklinePoints(
    selectedAgentEvents.map((e) => Math.max(e.duration_ms ?? 25, 10))
  );

  const selectedStatus = selectedAgentMeta
    ? runtimeByAgent[selectedAgentMeta.id]?.status || "idle"
    : "idle";

  const replayCaption = isReplaying && replaySteps.length > 0
    ? replaySteps[replayIndex % replaySteps.length].caption
    : undefined;

  return (
    <div className="min-w-0 rounded-2xl bg-[#f5eef7] p-5 md:p-6 text-slate-900 space-y-4">
      {/* Top Light Command Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <span className="rounded-full bg-white px-3.5 py-1.5 text-xs font-bold text-slate-900 shadow-sm border border-slate-200">
            ● Command Center
          </span>
          <div className="min-w-0">
            <h2 className="text-xl font-bold text-slate-900">Autonomous Research Floor</h2>
            <p className="text-xs text-slate-500">
              {agents.length > 0 ? `${health?.agent_count ?? 9} Agents + 1 HITL Gate` : "Loading agents"} · LLM:{" "}
              <span className="font-mono font-semibold text-blue-700">
                {String(health?.llm?.provider || "-")}
              </span>{" "}
              ({health?.llm?.available ? "ready" : "offline"})
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sessionsData && sessionsData.sessions.length > 0 && (
            <select
              value={activeSessionId || ""}
              onChange={(e) => setActiveSessionId(e.target.value)}
              className="max-w-[230px] rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs font-medium text-slate-700 shadow-sm"
            >
              {sessionsData.sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  [{s.status}] {s.title.slice(0, 34)}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={() => setShowLauncher((v) => !v)}
            className="rounded-lg bg-[#2563EB] px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-blue-700"
          >
            + New research
          </button>
          <Link
            href="/research/new"
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Upload Docs
          </Link>
        </div>
      </div>

      {/* Sequential Workflow Stepper Strip (Makes overall flow immediately readable) */}
      <div className="flex items-center gap-1.5 overflow-x-auto rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm">
        {agents.map((ag, idx) => {
          const st = runtimeByAgent[ag.id]?.status || "idle";
          const isSel = selectedAgentMeta?.id === ag.id;
          return (
            <div key={ag.id} className="flex items-center gap-1.5 shrink-0">
              <button
                onClick={() => setSelectedAgentId(ag.id)}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  isSel
                    ? "bg-[#2563EB] text-white"
                    : st === "done"
                    ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                    : st === "working"
                    ? "bg-blue-50 text-blue-800 border border-blue-300"
                    : st === "error"
                    ? "bg-rose-50 text-rose-800 border border-rose-200"
                    : "bg-slate-50 text-slate-600 border border-slate-200"
                }`}
              >
                <span className="font-mono opacity-75">{String(ag.step).padStart(2, "0")}</span>
                <span>{ag.name.replace(" Agent", "")}</span>
              </button>
              {idx < agents.length - 1 && <span className="text-slate-300 text-xs">→</span>}
            </div>
          );
        })}
      </div>

      {/* Quick Launch Research Bar */}
      {showLauncher && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            launchResearch(quickGoal);
          }}
          className="rounded-xl border border-blue-200 bg-white p-4 shadow-sm space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-blue-700">
              Launch Live Research Directly on 3D Floor (Real LLM + Hybrid RAG + Web)
            </span>
            {health?.llm?.available ? (
              <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                LLM Ready: {String(health.llm.provider)} / {String(health.llm.model || "")}
              </span>
            ) : (
              <Link
                href="/settings"
                className="rounded-full bg-amber-50 border border-amber-300 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800 hover:bg-amber-100"
              >
                LLM Offline ({String(health?.llm?.provider || "-")}) · Configure in Settings ▸
              </Link>
            )}
          </div>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="text"
              required
              value={quickGoal}
              onChange={(e) => setQuickGoal(e.target.value)}
              placeholder="Ask a real question (e.g., Summarize skills and experience from RITIK MOTWANI resume.pdf)"
              className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={launching}
              className="rounded-lg bg-[#2563EB] px-5 py-2 text-xs font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
            >
              {launching ? "Starting..." : "Run Agents"}
            </button>
          </div>
        </form>
      )}

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      {/* Main Stage: 3D Isometric Canvas + Slide-Over Agent Inspector Drawer */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className={selectedAgentMeta ? "xl:col-span-8 min-w-0" : "xl:col-span-12 min-w-0"}>
          <AgentCommandCenter3D
            agents={agents}
            runtimeByAgent={runtimeByAgent}
            activeAgentId={activeAgentId}
            flowSourceId={flowSourceId}
            flowTargetId={flowTargetId}
            selectedAgentId={selectedAgentMeta?.id || null}
            onSelectAgent={(id) => setSelectedAgentId(id)}
            ragStats={ragStats}
            brainStats={brainStats}
            pipelineStats={{
              total: sessionsData?.summary.total ?? 0,
              running: sessionsData?.summary.running ?? 0,
              completed: sessionsData?.summary.completed ?? 0,
              failed: sessionsData?.summary.failed ?? 0,
            }}
            callouts={callouts}
            isReplaying={isReplaying}
            onToggleReplay={() => {
              setReplayIndex(0);
              setIsReplaying((v) => !v);
            }}
            replayCaption={replayCaption}
          />
        </div>

        {/* Right Slide-Over Agent Inspector Drawer */}
        {selectedAgentMeta && (
          <aside className="xl:col-span-4 min-w-0 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col justify-between space-y-4">
            <div className="space-y-4">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span className="truncate">
                  Floor › {selectedAgentMeta.stage} ›{" "}
                  <strong className="text-slate-700">{selectedAgentMeta.name}</strong>
                </span>
                <button
                  onClick={() => setSelectedAgentId(null)}
                  className="rounded px-1.5 py-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                >
                  ✕
                </button>
              </div>

              <div className="flex items-start gap-3">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#2563EB] text-sm font-bold text-white">
                  {String(selectedAgentMeta.step).padStart(2, "0")}
                </div>
                <div className="min-w-0">
                  <h3 className="text-base font-bold text-slate-900">{selectedAgentMeta.name}</h3>
                  <p className="text-xs text-slate-500">{selectedAgentMeta.role}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-semibold ${
                        selectedStatus === "working"
                          ? "bg-blue-50 text-blue-700"
                          : selectedStatus === "done"
                          ? "bg-emerald-50 text-emerald-700"
                          : selectedStatus === "error"
                          ? "bg-rose-50 text-rose-700"
                          : selectedStatus === "paused"
                          ? "bg-amber-50 text-amber-700"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      ● {selectedStatus.toUpperCase()}
                    </span>
                    <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 font-medium text-indigo-700">
                      {selectedAgentMeta.stage}
                    </span>
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  DOING NOW
                </div>
                <div className="mt-1 text-xs font-medium text-slate-800">
                  {runtimeByAgent[selectedAgentMeta.id]?.lastMessage || selectedAgentMeta.role}
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div className="rounded-xl border border-slate-200 p-2.5">
                  <div className="text-[10px] text-slate-400">Events run</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {runtimeByAgent[selectedAgentMeta.id]?.eventCount ?? 0}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-2.5">
                  <div className="text-[10px] text-slate-400">Avg latency</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {runtimeByAgent[selectedAgentMeta.id]?.avgLatencyMs ?? 0}ms
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 p-2.5">
                  <div className="text-[10px] text-slate-400">Session iter</div>
                  <div className="mt-1 text-lg font-bold text-slate-900">
                    {sessionDetail?.iteration_count ?? 0}
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 p-3">
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  ACTIVITY, AGENT LATENCY TRACE
                </div>
                <svg viewBox="0 0 260 54" className="mt-2 h-14 w-full overflow-visible">
                  <polyline fill="none" stroke="#4F46E5" strokeWidth="2" points={selectedSparkline} />
                </svg>
              </div>

              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  OUTPUT & FILE
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5 text-[11px]">
                  <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-slate-700">
                    {selectedAgentMeta.output}
                  </span>
                  <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-slate-500">
                    {selectedAgentMeta.file}
                  </span>
                </div>
              </div>

              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  RECENT ACTIVITY
                </div>
                <div className="mt-1.5 max-h-28 overflow-y-auto space-y-1.5 text-xs">
                  {selectedAgentEvents.length > 0 ? (
                    [...selectedAgentEvents].reverse().slice(0, 5).map((ev, idx) => (
                      <div key={idx} className="flex items-start justify-between gap-2 text-slate-700">
                        <span className="truncate">
                          <span className={ev.status === "error" ? "text-rose-500" : "text-blue-600"}>●</span>{" "}
                          {ev.message}
                        </span>
                        <span className="shrink-0 font-mono text-[10px] text-slate-400">
                          i{ev.iteration}
                        </span>
                      </div>
                    ))
                  ) : (
                    <div className="text-slate-400">No events recorded for this agent in selected session.</div>
                  )}
                </div>
              </div>
            </div>

            <div className="border-t border-slate-200 pt-3 space-y-2">
              {sessionDetail?.status === "paused_hitl" ? (
                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => sendHitl("approve")}
                    className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
                  >
                    Approve Action
                  </button>
                  <button
                    onClick={() => sendHitl("reject")}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
                  >
                    Reject
                  </button>
                  <button
                    onClick={() => sendHitl("stop")}
                    className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700"
                  >
                    Stop
                  </button>
                </div>
              ) : (
                <div className="flex gap-2">
                  {activeSessionId && (
                    <Link
                      href={`/research/${activeSessionId}`}
                      className="flex-1 rounded-lg bg-[#2563EB] px-3 py-2 text-center text-xs font-semibold text-white hover:bg-blue-700"
                    >
                      Open Full Logs
                    </Link>
                  )}
                  {(sessionDetail?.status === "completed" || sessionDetail?.status === "failed") &&
                    activeSessionId && (
                      <Link
                        href={`/reports/${activeSessionId}`}
                        className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-center text-xs font-semibold text-slate-800 hover:bg-slate-50"
                      >
                        View Report
                      </Link>
                    )}
                </div>
              )}
            </div>
          </aside>
        )}
      </div>

      {/* User Question -> Loop Iterations -> Answers & Shared Brain Division */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
                Question · Loop Count · Per-Iteration Answers
              </h3>
              <p className="text-xs text-slate-500">
                Saved in database & updated live per iteration — see what the user asked, what each loop returned, and when the right answer was found.
              </p>
            </div>
            <div className="flex flex-wrap gap-2 text-[11px]">
              <span className="rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 font-semibold text-blue-700">
                Loops Run: {sessionDetail?.iteration_count ?? 0}
              </span>
              <span className="rounded-full bg-indigo-50 border border-indigo-200 px-2.5 py-0.5 font-semibold text-indigo-700">
                Tool Queries: {sessionDetail?.tool_call_count ?? 0}
              </span>
              {loopBreakdown.foundAt ? (
                <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 font-semibold text-emerald-700">
                  Right Answer Found: Loop #{loopBreakdown.foundAt} ✓
                </span>
              ) : sessionDetail?.status === "failed" ? (
                <span className="rounded-full bg-rose-50 border border-rose-200 px-2.5 py-0.5 font-semibold text-rose-700">
                  Failed Before Completion
                </span>
              ) : (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-semibold text-slate-600">
                  Status: {sessionDetail?.status || "idle"}
                </span>
              )}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              USER QUESTION (GOAL PROMPT)
            </div>
            <div className="mt-1 text-sm font-semibold text-slate-900">
              {sessionDetail?.goal?.raw_prompt ||
                sessionDetail?.title ||
                "No active session yet — click '+ New research' or open New Research to ask a real question."}
            </div>
            {sessionDetail?.error_message && (
              <div className="mt-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
                Error: {sessionDetail.error_message}
              </div>
            )}
          </div>

          {loopBreakdown.rows.length > 0 ? (
            <div className="space-y-3 max-h-[380px] overflow-y-auto pr-1">
              {loopBreakdown.rows.map((row) => (
                <div
                  key={row.iteration}
                  className={`rounded-xl border p-3.5 space-y-2.5 ${
                    row.answerFound
                      ? "border-emerald-300 bg-emerald-50/40"
                      : "border-slate-200 bg-white"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-bold text-white">
                        Loop #{row.iteration}
                      </span>
                      {row.answerFound && (
                        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                          Correct Answer Confirmed ✓
                        </span>
                      )}
                    </div>
                    {row.evaluation && (
                      <div className="flex flex-wrap gap-2 text-[11px] text-slate-600">
                        <span>Cov: {Math.round(row.evaluation.coverage_score)}%</span>
                        <span>Evid: {Math.round(row.evaluation.evidence_score)}%</span>
                        <span className="font-mono font-semibold text-indigo-700">
                          {row.evaluation.decision || "continue"}
                        </span>
                      </div>
                    )}
                  </div>

                  {row.items.length > 0 ? (
                    <div className="space-y-2">
                      {row.items.map((item) => (
                        <div
                          key={item.taskKey}
                          className="rounded-lg border border-slate-200/80 bg-slate-50/60 p-2.5 text-xs space-y-1"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-slate-800">
                              <span className="font-mono text-blue-700">[{item.toolName}]</span> Query:{" "}
                              {item.query}
                            </span>
                            <span className="font-mono text-[10px] text-slate-500">
                              {item.status} · {item.durationMs}ms
                            </span>
                          </div>
                          {item.answerSummary ? (
                            <div className="text-slate-700">
                              <strong className="text-slate-800">Answer:</strong> {item.answerSummary}
                            </div>
                          ) : item.errorMessage ? (
                            <div className="text-rose-700">Tool error: {item.errorMessage}</div>
                          ) : null}
                          {item.extractedFacts.length > 0 && (
                            <ul className="list-disc pl-4 text-[11px] text-slate-600 space-y-0.5">
                              {item.extractedFacts.slice(0, 3).map((fact, idx) => (
                                <li key={idx}>{fact}</li>
                              ))}
                            </ul>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-xs text-slate-500">
                      Evaluation / synthesis step ran without extra tool calls in this iteration.
                    </div>
                  )}

                  {row.evaluation?.reason && (
                    <div className="text-[11px] text-slate-600 border-t border-slate-100 pt-1.5">
                      <strong className="text-slate-700">Director Decision Reason:</strong>{" "}
                      {row.evaluation.reason}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-200 p-6 text-center text-xs text-slate-500">
              No loop iterations recorded in database yet. Run a real query to see step-by-step queries, tool answers, and convergence here.
            </div>
          )}
        </div>

        {/* Clear Shared Brain vs Agents Responsibility Split */}
        <div className="lg:col-span-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <div>
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
              Shared Brain vs Agent Division
            </h3>
            <p className="text-xs text-slate-500">
              Clear separation between shared state memory and specialized workers.
            </p>
          </div>
          <div className="rounded-xl border border-indigo-200 bg-indigo-50/60 p-3 text-xs space-y-1">
            <div className="font-bold text-indigo-900">🧠 Shared Brain (ResearchState + SQLite DB)</div>
            <p className="text-indigo-800/90 leading-relaxed">
              Holds the user goal, loop counter (<code>iteration_count</code>), tool call budget, collected sources &amp; observations, missing gaps, and checkpoint history so every agent reads/writes one source of truth.
            </p>
          </div>
          <div className="space-y-2 text-xs">
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <strong className="text-slate-900">1. Goal + Planner:</strong> Parses prompt &amp; breaks it into sub-tasks.
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <strong className="text-slate-900">2. Tool Router + Action Runner:</strong> Queries Qdrant/BM25 RAG Vault, Web Search, and Python/Calc tools.
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <strong className="text-slate-900">3. Observer + Evaluator:</strong> Extracts facts, scores coverage/evidence, and flags missing requirements.
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <strong className="text-slate-900">4. Director + HITL Gate:</strong> Decides loop vs stop and pauses for human approval when needed.
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
              <strong className="text-slate-900">5. Verifier + Report Writer:</strong> Audits citations against sources and writes the final Markdown report.
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Action & Queue Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm flex items-start gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-orange-500 text-xs font-bold text-white">
            D
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-orange-600">
              DECISION ENGINE · ITER {brainStats.iteration}
            </div>
            <div className="text-xs text-slate-700">
              {audit?.decisions?.filter(Boolean).slice(-1)[0]
                ? `Latest decision: ${audit.decisions.filter(Boolean).slice(-1)[0]}`
                : sessionDetail?.error_message || "Ready to route tasks with programmatic guardrails."}
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setSelectedAgentId("decision_engine")}
                className="rounded-lg bg-[#2563EB] px-3 py-1 text-xs font-semibold text-white hover:bg-blue-700"
              >
                Inspect ▸
              </button>
              {sessionDetail?.status === "paused_hitl" && (
                <button
                  onClick={() => sendHitl("approve")}
                  className="rounded-lg border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700"
                >
                  Approve
                </button>
              )}
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm flex items-start gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">
            R
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-blue-600">
              RAG VAULT · {ragStats.chunks} CHUNKS
            </div>
            <div className="text-xs text-slate-700">
              {ragStats.docs} indexed document(s) in Qdrant + BM25 hybrid retrieval store.
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setSelectedAgentId("action_execution")}
                className="rounded-lg bg-[#2563EB] px-3 py-1 text-xs font-semibold text-white hover:bg-blue-700"
              >
                Inspect ▸
              </button>
              <Link
                href="/research/new"
                className="rounded-lg border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700"
              >
                Upload
              </Link>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm flex items-start gap-3">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-xs font-bold text-white">
            A
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <div className="text-[11px] font-bold uppercase tracking-wider text-emerald-600">
              LOG AUDIT · {audit?.healthy ? "HEALTHY" : `${audit?.error_count ?? 0} ERRORS`}
            </div>
            <div className="text-xs text-slate-700">
              Coverage {brainStats.coverage}% · Evidence {brainStats.evidence}% · Events{" "}
              {audit?.total_events ?? 0}
            </div>
            <div className="flex gap-2">
              {activeSessionId && (
                <Link
                  href={`/research/${activeSessionId}`}
                  className="rounded-lg bg-[#2563EB] px-3 py-1 text-xs font-semibold text-white hover:bg-blue-700"
                >
                  Trace Logs ▸
                </Link>
              )}
              <Link
                href="/history"
                className="rounded-lg border border-slate-200 bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700"
              >
                History
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Clear List of All 9 Agents + HITL Gate below Floor */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-800">
            All Agents in This Project ({health?.agent_count ?? 9} Agents + 1 HITL Gate)
          </h3>
          <span className="text-xs text-slate-500">Click any card to focus on the 3D floor</span>
        </div>
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
          {agents.map((ag) => {
            const st = runtimeByAgent[ag.id]?.status || "idle";
            return (
              <button
                key={ag.id}
                onClick={() => setSelectedAgentId(ag.id)}
                className={`text-left rounded-xl border p-3 transition ${
                  selectedAgentMeta?.id === ag.id
                    ? "border-blue-600 bg-blue-50/70"
                    : "border-slate-200 bg-slate-50/60 hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] font-bold text-blue-700">
                    #{String(ag.step).padStart(2, "0")}
                  </span>
                  <span className="text-[10px] font-semibold uppercase text-slate-500">{st}</span>
                </div>
                <div className="mt-1 text-xs font-bold text-slate-900">{ag.name}</div>
                <div className="mt-1 line-clamp-2 text-[11px] text-slate-600">{ag.role}</div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
