// The shapes of the data the backend sends and receives.
// Each type mirrors a Pydantic model in backend/api/schemas.py: if you change
// one side, change the other to match.
//
// TypeScript reminders:
//   string | null   means "a string, or null" (Python: Optional[str])
//   string[]        means "a list of strings" (Python: list[str])
//   "a" | "b"       means "exactly one of these words" (Python: Literal["a", "b"])

export type Route = "music" | "invoice" | "both" | "unclear";

/** One user message. Mirrors ChatRequest. */
export type ChatRequest = {
  message: string;
  thread_id: string;
};

/** Saved music preferences. Mirrors Preferences. */
export type Preferences = {
  favorite_genre: string | null;
  favorite_artist: string | null;
  liked_songs: string[];
  recent_artist: string | null;
  recent_genre: string | null;
};

/** The assistant's reply. Mirrors ChatResponse. */
export type ChatResponse = {
  answer: string; // Markdown
  route: Route;
  tools_used: string[];
  verified: boolean;
  customer_id: number | null;
  needs_verification: boolean;
};

/** What the sidebar shows. Mirrors SessionInfo. */
export type SessionInfo = {
  thread_id: string;
  known: boolean; // false = the backend has no saved history for this conversation
  verified: boolean;
  customer_id: number | null;
  preferences: Preferences;
};

/** Mirrors SamplesResponse. */
export type SamplesResponse = {
  questions: string[];
};

/** Mirrors ResetResponse. */
export type ResetResponse = {
  thread_id: string;
  reset: boolean;
};

// ---------- Used only by the frontend ----------

/** One bubble in the chat. Not sent to the backend. */
export type Message = {
  id: string;
  // "notice": a line from the app itself, not a chat bubble (e.g. "the assistant
  // no longer remembers the messages above"). Never sent to the backend.
  role: "user" | "assistant" | "notice";
  content: string;
  error?: boolean; // true when this bubble reports a failure instead of an answer
  details?: AnswerDetails; // only on assistant answers; shown under "How I answered"
};

/** How an answer was produced. Saved with the message so it survives a refresh. */
export type AnswerDetails = {
  route: Route;
  steps: string[];      // labels of the steps that ran, in order
  tools_used: string[]; // database tools the agents called
  verified: boolean;
  customer_id: number | null;
};

// ---------- Streaming events (backend/api/streaming.py) ----------

/** One step of the agent pipeline, e.g. { node: "music", label: "Searching the music catalog" }. */
export type PlanStep = {
  node: string;
  label: string;
};

/**
 * The events POST /api/chat/stream sends, one at a time.
 * The "type" field says which kind it is, and TypeScript uses it to know
 * which other fields exist (this is called a "discriminated union").
 */
export type StreamEvent =
  | { type: "plan"; steps: PlanStep[]; route?: Route }
  | { type: "step"; node: string; label: string }
  | ({ type: "answer" } & ChatResponse)
  | { type: "error"; detail: string };

/**
 * What the progress bar shows while a reply is on its way (frontend only).
 * `steps` is the latest plan from the backend; `done` lists the nodes that
 * have finished so far. Progress = finished planned steps / planned steps.
 */
export type AgentProgress = {
  steps: PlanStep[];
  done: string[];
};
