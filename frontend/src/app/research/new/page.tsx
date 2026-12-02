"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface IndexedDoc {
  id: string;
  filename: string;
  chunk_count: number;
  status: string;
}

interface RagHit {
  filename?: string;
  page_number?: number;
  score?: number;
  text?: string;
}

export default function NewResearchPage() {
  const router = useRouter();
  const [goal, setGoal] = useState("");
  const [instructions, setInstructions] = useState("");
  const [outputFormat, setOutputFormat] = useState("markdown");
  const [maxIterations, setMaxIterations] = useState(6);
  const [useWeb, setUseWeb] = useState(true);
  const [useRag, setUseRag] = useState(true);
  const [enableHitl, setEnableHitl] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [docs, setDocs] = useState<IndexedDoc[]>([]);
  const [ragTestQuery, setRagTestQuery] = useState("");
  const [ragHits, setRagHits] = useState<RagHit[] | null>(null);
  const [ragSearching, setRagSearching] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function refreshDocs() {
    const res = await apiFetch<{ documents: IndexedDoc[] }>("/api/documents").catch(() => ({
      documents: [],
    }));
    setDocs(res.documents);
  }

  useEffect(() => {
    refreshDocs();
  }, []);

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
      setUploadStatus(`Indexed ${res.filename} (${res.chunk_count} chunks) into Hybrid RAG.`);
      await refreshDocs();
    } catch (err: unknown) {
      setUploadStatus(`Upload error: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function handleTestRagSearch() {
    if (!ragTestQuery.trim()) return;
    setRagSearching(true);
    try {
      const res = await apiFetch<{ hits: RagHit[] }>("/api/documents/search", {
        method: "POST",
        body: JSON.stringify({ query: ragTestQuery.trim(), top_k: 3 }),
      });
      setRagHits(res.hits ?? []);
    } catch {
      setRagHits([]);
    } finally {
      setRagSearching(false);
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
          <label className="block text-sm font-medium text-slate-200">
            Step 1 · Apna Question / Research Query Yahan Likhein
          </label>
          <textarea
            rows={4}
            required
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="e.g., Summarize skills, education, and projects from RITIK MOTWANI resume.pdf"
            className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm text-white placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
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

        <div className="rounded-lg border border-dashed border-slate-700 p-4 space-y-3">
          <div>
            <label className="block text-sm font-medium text-slate-200">
              Step 2 · Upload Knowledge Base Document (PDF, DOCX, TXT, MD)
            </label>
            <input type="file" accept=".pdf,.docx,.txt,.md" onChange={handleFileUpload} className="mt-2 text-xs text-slate-300" />
            {uploadStatus && <p className="mt-2 text-xs text-indigo-300">{uploadStatus}</p>}
          </div>

          <div className="border-t border-slate-800 pt-3 space-y-2">
            <div className="text-xs font-semibold text-slate-300">
              Indexed Documents in RAG Vault ({docs.length} file{docs.length === 1 ? "" : "s"} ·{" "}
              {docs.reduce((acc, d) => acc + (d.chunk_count || 0), 0)} chunks):
            </div>
            {docs.length > 0 ? (
              <div className="flex flex-wrap gap-1.5">
                {docs.map((d) => (
                  <span
                    key={d.id}
                    className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] text-slate-200"
                  >
                    {d.filename} ({d.chunk_count} chunks · {d.status})
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No documents indexed yet.</p>
            )}

            <div className="flex flex-col sm:flex-row gap-2 pt-1">
              <input
                type="text"
                value={ragTestQuery}
                onChange={(e) => setRagTestQuery(e.target.value)}
                placeholder="Direct RAG Check: test if your PDF chunks match a keyword..."
                className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white placeholder:text-slate-500"
              />
              <button
                type="button"
                onClick={handleTestRagSearch}
                disabled={ragSearching}
                className="rounded-lg border border-indigo-500/60 bg-indigo-950/50 px-3 py-1.5 text-xs font-medium text-indigo-200 hover:bg-indigo-900/50"
              >
                {ragSearching ? "Searching..." : "Verify in RAG"}
              </button>
            </div>
            {ragHits !== null && (
              <div className="space-y-1.5 pt-1 text-xs">
                {ragHits.length > 0 ? (
                  ragHits.map((h, i) => (
                    <div key={i} className="rounded bg-slate-900/90 p-2 text-slate-300">
                      <span className="font-semibold text-emerald-400">
                        {h.filename} (p.{h.page_number ?? 1}, score: {(h.score ?? 0).toFixed(3)}):
                      </span>{" "}
                      {(h.text || "").slice(0, 180)}...
                    </div>
                  ))
                ) : (
                  <div className="text-amber-300">No matching chunks found for that keyword.</div>
                )}
              </div>
            )}
          </div>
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
