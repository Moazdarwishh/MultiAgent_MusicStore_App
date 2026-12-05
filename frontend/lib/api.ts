// Every call the frontend makes to the FastAPI backend goes through this file.
// Components never call fetch() themselves: they call these functions, so the
// backend's address, error handling and data shapes live in one place.

import type {
  ChatResponse,
  ResetResponse,
  SamplesResponse,
  SessionInfo,
  StreamEvent,
} from "./types";

// Where the backend runs. Set in .env.local; falls back to the usual address.
// Only variables starting with NEXT_PUBLIC_ are visible to code in the browser.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** An error with a message that is safe to show to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number, // HTTP status code; 0 means the server could not be reached
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// True under `npm run dev`, false in the built site visitors use. Next fills
// this in when it builds the page, so it costs nothing in the browser.
export const IS_DEV = process.env.NODE_ENV === "development";

// Developers get the address to check; visitors get a plain explanation
// (the free server sleeps when idle and takes a moment to wake up).
const UNREACHABLE = IS_DEV
  ? `Can't reach the server at ${API_URL}. Is the backend running?`
  : "Can't reach the server right now. It may be waking up, so please try again in a minute.";

/** Pull a readable message out of a FastAPI error response. */
async function errorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    // FastAPI sends { detail: "text" } for most errors, and
    // { detail: [{ msg: "..." }, ...] } when a request fails validation (422).
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    }
  } catch {
    // The body wasn't JSON; fall through to the generic message.
  }
  return `Request failed (${res.status} ${res.statusText})`;
}

/** Shared helper for the simple JSON endpoints. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(UNREACHABLE, 0); // network error: server down, wrong port...
  }
  if (!res.ok) throw new ApiError(await errorMessage(res), res.status);
  return res.json() as Promise<T>;
}

function postJson(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

// encodeURIComponent makes any thread ID safe to put inside a URL.
const threadPath = (threadId: string) => `/api/session/${encodeURIComponent(threadId)}`;

// ---------- The endpoints ----------

export function checkHealth(): Promise<{ status: string }> {
  return request("/api/health");
}

/** Send a message and wait for the full reply (no progress updates). */
export function sendMessage(message: string, threadId: string): Promise<ChatResponse> {
  return request("/api/chat", postJson({ message, thread_id: threadId }));
}

export function getSession(threadId: string): Promise<SessionInfo> {
  return request(threadPath(threadId));
}

export function resetSession(threadId: string): Promise<ResetResponse> {
  return request(`${threadPath(threadId)}/reset`, { method: "POST" });
}

export async function getSamples(): Promise<string[]> {
  const data = await request<SamplesResponse>("/api/samples");
  return data.questions;
}

/**
 * Send a message and receive progress events while the agents work.
 *
 * `onEvent` is called for every event as it arrives (plan, step, answer),
 * so the page can move its progress bar. The returned promise resolves with
 * the final answer, or rejects with an ApiError.
 *
 * `signal` lets the caller cancel, e.g. if the user leaves the page.
 */
export async function streamMessage(
  message: string,
  threadId: string,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/chat/stream`, {
      ...postJson({ message, thread_id: threadId }),
      signal,
    });
  } catch (err) {
    if (signal?.aborted) throw err; // the caller cancelled on purpose
    throw new ApiError(UNREACHABLE, 0);
  }
  if (!res.ok || !res.body) throw new ApiError(await errorMessage(res), res.status);

  // The response arrives in chunks. A chunk may hold several events, or only
  // part of one, so we collect text in `buffer` and cut out complete events,
  // each of which ends with a blank line ("\n\n").
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let answer: ChatResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);

      // Each event is "data: {json}". Ignore anything else (e.g. comments).
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim())
        .join("\n");
      if (!data) continue;

      const event = JSON.parse(data) as StreamEvent;
      onEvent(event);

      if (event.type === "error") throw new ApiError(event.detail, 502);
      if (event.type === "answer") {
        answer = {
          answer: event.answer,
          route: event.route,
          tools_used: event.tools_used,
          verified: event.verified,
          customer_id: event.customer_id,
          needs_verification: event.needs_verification,
        };
      }
    }
  }

  if (!answer) throw new ApiError("The connection closed before an answer arrived.", 502);
  return answer;
}
