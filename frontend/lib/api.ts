import type { ChatAction, ChatMessage, Portfolio, Snapshot, WatchItem } from "./types";

export class ApiError extends Error {}

function detailMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? String(d)).join("; ");
  return "Request failed";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(detailMessage(body?.detail) || `HTTP ${res.status}`);
  return body as T;
}

const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  portfolio: () => request<Portfolio>("/api/portfolio"),
  history: () => request<Snapshot[]>("/api/portfolio/history"),
  trade: (ticker: string, quantity: number, side: "buy" | "sell") =>
    request<{ portfolio: Portfolio }>("/api/portfolio/trade", post({ ticker, quantity, side })),
  watchlist: () => request<WatchItem[]>("/api/watchlist"),
  addTicker: (ticker: string) => request<WatchItem>("/api/watchlist", post({ ticker })),
  removeTicker: (ticker: string) =>
    request<void>(`/api/watchlist/${encodeURIComponent(ticker)}`, { method: "DELETE" }),
  chatHistory: () => request<ChatMessage[]>("/api/chat"),
  chat: (message: string) =>
    request<{ message: string; actions: ChatAction[] | null }>("/api/chat", post({ message })),
};

/** The backend may store actions as a JSON string; normalise to an array. */
export function parseActions(raw: unknown): ChatAction[] {
  if (Array.isArray(raw)) return raw;
  if (typeof raw === "string" && raw) {
    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }
  return [];
}
