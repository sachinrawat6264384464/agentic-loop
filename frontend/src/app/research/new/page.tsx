"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function NewResearchPage() {
  const router = useRouter();
  const [goal, setGoal] = useState(
    "Research Agentic RAG in depth. Explain its architecture, workflow, components, frameworks, applications, advantages, limitations and implementation process."
  );
  const [instructions, setInstructions] = useState("");
  const [outputFormat, setOutputFormat] = useState("markdown");
  const [maxIterations, setMaxIterations] = useState(6);
  const [useWeb, setUseWeb] = useState(true);
  const [useRag, setUseRag] = useState(true);
  const [enableHitl, setEnableHitl] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadStatus("Uploading and indexing into Qdrant + BM25...");
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch<{ filename: string; chunk_count: number }>("/api/documents/upload", {
        method: "POST",
        body: form,
      });
      setUploadStatus(`Indexed ${res.filename} (${res.chunk_count} chunks).`);
    } catch (err: unknown) {
      setUploadStatus(`Upload error: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const res = await apiFetch<{ session_id: string }>("/api/research", {
        method: "POST",
        body: JSON.stringify({
          goal,
          instructions,
          output_format: outputFormat,
          max_iterations: maxIterations,
          use_web: useWeb,
          use_rag: useRag,
          enable_hitl: enableHitl,
        }),
      });
      router.push(`/research/${res.session_id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Start New Autonomous Research</h2>
        <p className="text-sm text-slate-400">
          Submit a research goal, optionally index local PDF/DOCX/TXT files, and watch the agentic loop execute.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5 rounded-xl border border-slate-800 bg-[#0d1321] p-6">
        <div>
          <label className="block text-sm font-medium text-slate-200">Research Goal</label>
          <textarea
            rows={4}
            required
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-200">Additional Instructions (optional)</label>
          <input
            type="text"
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="e.g., Focus on production trade-offs and include comparison tables"
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-sm font-medium text-slate-200">Output Format</label>
            <select
              value={outputFormat}
              onChange={(e) => setOutputFormat(e.target.value)}
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white"
            >
              <option value="markdown">Structured Markdown Report</option>
              <option value="executive_brief">Executive Brief</option>
              <option value="technical_deep_dive">Technical Deep Dive</option>
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-200">Max Loop Iterations</label>
            <input
              type="number"
              min={1}
              max={20}
              value={maxIterations}
              onChange={(e) => setMaxIterations(Number(e.target.value))}
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-6 pt-1 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={useWeb} onChange={(e) => setUseWeb(e.target.checked)} />
            Enable Web Search
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={useRag} onChange={(e) => setUseRag(e.target.checked)} />
            Enable Hybrid RAG
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={enableHitl} onChange={(e) => setEnableHitl(e.target.checked)} />
            Enable HITL Approval Gate
          </label>
        </div>

        <div className="rounded-lg border border-dashed border-slate-700 p-4">
          <label className="block text-sm font-medium text-slate-200">
            Upload Knowledge Base Document (PDF, DOCX, TXT, MD)
          </label>
          <input type="file" accept=".pdf,.docx,.txt,.md" onChange={handleFileUpload} className="mt-2 text-xs text-slate-300" />
          {uploadStatus && <p className="mt-2 text-xs text-indigo-300">{uploadStatus}</p>}
        </div>

        {error && <div className="text-sm text-rose-400">{error}</div>}

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-lg bg-indigo-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
        >
          {submitting ? "Launching Agentic Loop..." : "Start Autonomous Research"}
        </button>
      </form>
    </div>
  );
}
