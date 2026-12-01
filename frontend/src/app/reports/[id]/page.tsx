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

  useEffect(() => {
    apiFetch<ReportData>(`/api/research/${params.id}`).then(setData).catch(() => {});
  }, [params.id]);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">{data?.title || "Research Report"}</h2>
          <p className="text-xs text-slate-400">
            Verified Claims: {data?.report?.verification_summary?.verified_claims ?? 0} /{" "}
            {data?.report?.verification_summary?.total_claims ?? 0}
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            href={`/research/${params.id}`}
            className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
          >
            Inspect Trace Logs
          </Link>
          <a
            href={`${API_BASE}/api/research/${params.id}/report/download`}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
          >
            Download Markdown
          </a>
        </div>
      </div>

      <article className="prose prose-invert max-w-none rounded-xl border border-slate-800 bg-[#0d1321] p-6">
        {data?.report ? (
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.report.markdown_content}</ReactMarkdown>
        ) : (
          <p className="text-sm text-slate-400">Report not yet generated.</p>
        )}
      </article>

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
