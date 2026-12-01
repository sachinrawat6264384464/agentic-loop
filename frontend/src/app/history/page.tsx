"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface LogSessionSummary {
  session_id: string;
  log_file: string;
  size_bytes: number;
  healthy: boolean;
  completed: boolean;
  total_events: number;
  error_count: number;
}

export default function HistoryPage() {
  const [logs, setLogs] = useState<LogSessionSummary[]>([]);

  useEffect(() => {
    apiFetch<{ sessions: LogSessionSummary[] }>("/api/logs/sessions")
      .then((res) => setLogs(res.sessions))
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">History & Execution Log Archive</h2>
        <p className="text-sm text-slate-400">
          Audit every JSONL session trace to confirm whether the agentic loop completed cleanly.
        </p>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#0d1321]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-800 text-xs uppercase text-slate-400">
            <tr>
              <th className="p-4">Session ID</th>
              <th className="p-4">Health</th>
              <th className="p-4">Events</th>
              <th className="p-4">Errors</th>
              <th className="p-4">Actions</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.session_id} className="border-b border-slate-800/60">
                <td className="p-4 font-mono text-xs text-slate-200">{l.session_id}</td>
                <td className="p-4">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${l.healthy ? "bg-emerald-950 text-emerald-300" : "bg-amber-950 text-amber-300"}`}>
                    {l.healthy ? "HEALTHY" : "CHECK"}
                  </span>
                </td>
                <td className="p-4 text-slate-300">{l.total_events}</td>
                <td className="p-4 text-slate-300">{l.error_count}</td>
                <td className="p-4 flex gap-3 text-xs">
                  <Link href={`/research/${l.session_id}`} className="text-indigo-400 hover:underline">
                    Inspect Logs
                  </Link>
                  {l.completed && (
                    <Link href={`/reports/${l.session_id}`} className="text-emerald-400 hover:underline">
                      Report
                    </Link>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
