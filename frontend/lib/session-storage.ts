// Remembers the conversation in the browser's localStorage, so refreshing the
// page keeps the same chat. localStorage is a small key-value store that each
// website gets in the browser; it survives refreshes and restarts.
//
// Every access is wrapped in try/catch: localStorage can be unavailable
// (private browsing, storage full), and the chat must still work without it.

import type { Message } from "./types";

const THREAD_KEY = "music-store:thread-id";
const messagesKey = (threadId: string) => `music-store:messages:${threadId}`;

/** A random unique ID. Falls back for browsers without crypto.randomUUID. */
export function newId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

/** The current conversation's ID, creating and saving one the first time. */
export function loadThreadId(): string {
  try {
    const saved = localStorage.getItem(THREAD_KEY);
    if (saved) return saved;
    const id = newId();
    localStorage.setItem(THREAD_KEY, id);
    return id;
  } catch {
    return newId();
  }
}

/** Start a new conversation (used by the "New session" button in step 15). */
export function startNewThread(oldThreadId: string): string {
  const id = newId();
  try {
    localStorage.removeItem(messagesKey(oldThreadId));
    localStorage.setItem(THREAD_KEY, id);
  } catch {
    // Nothing to do: the new ID still works for this visit.
  }
  return id;
}

export function loadMessages(threadId: string): Message[] {
  try {
    const raw = localStorage.getItem(messagesKey(threadId));
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveMessages(threadId: string, messages: Message[]): void {
  try {
    localStorage.setItem(messagesKey(threadId), JSON.stringify(messages));
  } catch {
    // Storage full or blocked: the chat keeps working, it just won't survive a refresh.
  }
}
