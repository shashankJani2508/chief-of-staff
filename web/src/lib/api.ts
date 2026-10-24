/**
 * Thin fetch wrapper. All calls are same-origin (/api/* is rewritten to the FastAPI backend by
 * next.config.ts) so the session cookie travels without CORS. Nothing here caches responses:
 * personal content never goes to browser storage.
 */
import type { CommandOut, CommandResult } from "./types";

export class ApiError extends Error {
  status: number;
  offline: boolean;
  constructor(message: string, status: number, offline = false) {
    super(message);
    this.status = status;
    this.offline = offline;
  }
}

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method,
      credentials: "same-origin",
      cache: "no-store",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    const offline = typeof navigator !== "undefined" && !navigator.onLine;
    throw new ApiError(offline ? "Offline" : "Could not reach the server.", 0, true);
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status}).`;
    try {
      const data = (await res.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      /* body was not JSON */
    }
    throw new ApiError(detail, res.status);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  patch: <T>(url: string, body?: unknown) => request<T>("PATCH", url, body ?? {}),
  del: <T>(url: string) => request<T>("DELETE", url),
};

export async function sendCommand(text: string, context: Record<string, string>): Promise<CommandResult> {
  const out = await api.post<CommandOut>("/api/command", { text, context });
  return out.result;
}

/** Results of `post` actions may be a CommandResult or a bare body; normalise to a CommandResult. */
export function asResult(data: unknown, fallback: string): CommandResult {
  if (data && typeof data === "object") {
    const d = data as { type?: unknown; result?: unknown };
    if (d.result && typeof d.result === "object" && "type" in (d.result as object)) return d.result as CommandResult;
    if (typeof d.type === "string") return data as CommandResult;
  }
  return { type: "message", text: fallback };
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.offline ? "Offline. Check your connection." : e.message;
  return "Something went wrong.";
}
