"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

interface RuntimeSettings {
  llm_provider: string;
  ollama_base_url: string;
  ollama_model: string;
  openai_model: string;
  max_iterations: number;
  max_tool_calls: number;
  enable_hitl: boolean;
  use_reranker: boolean;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<RuntimeSettings | null>(null);
  const [saved, setSaved] = useState("");

  useEffect(() => {
    apiFetch<RuntimeSettings>("/api/settings").then(setSettings).catch(() => {});
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    const updated = await apiFetch<RuntimeSettings>("/api/settings", {
      method: "PATCH",
      body: JSON.stringify({
        llm_provider: settings.llm_provider,
        ollama_model: settings.ollama_model,
        openai_model: settings.openai_model,
        max_iterations: settings.max_iterations,
        max_tool_calls: settings.max_tool_calls,
        enable_hitl: settings.enable_hitl,
        use_reranker: settings.use_reranker,
      }),
    });
    setSettings(updated);
    setSaved("Runtime settings saved.");
  }

  if (!settings) {
    return <div className="text-sm text-slate-400">Loading settings from backend...</div>;
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Agent & Model Settings</h2>
        <p className="text-sm text-slate-400">
          Configure local Ollama or cloud LLM provider, loop budgets, HITL gate, and RAG reranker.
        </p>
      </div>

      <form onSubmit={handleSave} className="space-y-4 rounded-xl border border-slate-800 bg-[#0d1321] p-6">
        <div>
          <label className="block text-sm text-slate-200">LLM Provider</label>
          <select
            value={settings.llm_provider}
            onChange={(e) => setSettings({ ...settings, llm_provider: e.target.value })}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
          >
            <option value="ollama">Local Ollama (no paid API key)</option>
            <option value="openai">OpenAI / OpenAI-Compatible</option>
            <option value="mock">Mock (deterministic testing)</option>
          </select>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-sm text-slate-200">Ollama Model</label>
            <input
              type="text"
              value={settings.ollama_model}
              onChange={(e) => setSettings({ ...settings, ollama_model: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-sm text-slate-200">Cloud Model</label>
            <input
              type="text"
              value={settings.openai_model}
              onChange={(e) => setSettings({ ...settings, openai_model: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
            />
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="block text-sm text-slate-200">Max Iterations</label>
            <input
              type="number"
              value={settings.max_iterations}
              onChange={(e) => setSettings({ ...settings, max_iterations: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
            />
          </div>
          <div>
            <label className="block text-sm text-slate-200">Max Tool Calls</label>
            <input
              type="number"
              value={settings.max_tool_calls}
              onChange={(e) => setSettings({ ...settings, max_tool_calls: Number(e.target.value) })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2.5 text-sm text-white"
            />
          </div>
        </div>

        <div className="flex gap-6 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.enable_hitl}
              onChange={(e) => setSettings({ ...settings, enable_hitl: e.target.checked })}
            />
            Enable HITL Approval
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.use_reranker}
              onChange={(e) => setSettings({ ...settings, use_reranker: e.target.checked })}
            />
            Use Hybrid RAG Reranker
          </label>
        </div>

        {saved && <div className="text-xs text-emerald-400">{saved}</div>}

        <button type="submit" className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500">
          Save Settings
        </button>
      </form>
    </div>
  );
}
