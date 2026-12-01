import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Autonomous AI Research Agent",
  description: "Observable LangGraph Agentic Loop, Hybrid RAG & Citation Verification",
};

const NAV_ITEMS = [
  { href: "/", label: "Dashboard" },
  { href: "/research/new", label: "New Research" },
  { href: "/history", label: "History & Logs" },
  { href: "/settings", label: "Settings" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#090d16] text-slate-100 antialiased">
        <div className="flex min-h-screen flex-col md:flex-row">
          <aside className="w-full border-b border-slate-800 bg-[#0d1321] p-5 md:w-64 md:border-b-0 md:border-r">
            <div className="mb-8">
              <div className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                LangGraph + Hybrid RAG
              </div>
              <h1 className="mt-1 text-lg font-bold text-white">Research Agent</h1>
              <p className="mt-1 text-xs text-slate-400">Observable Agentic Loop</p>
            </div>
            <nav className="flex flex-row gap-2 overflow-x-auto md:flex-col">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800/80 hover:text-white"
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          </aside>
          <main className="flex-1 p-6 md:p-8">{children}</main>
        </div>
      </body>
    </html>
  );
}
