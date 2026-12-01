export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export interface SessionSummary {
  id: string;
  title: string;
  status: string;
  iteration_count: number;
  tool_call_count: number;
  created_at: string;
  updated_at: string;
}

export interface TraceEvent {
  timestamp: string;
  session_id: string;
  iteration: number;
  agent: string;
  event_type: string;
  status: string;
  message: string;
  duration_ms: number | null;
  data: Record<string, unknown>;
}
