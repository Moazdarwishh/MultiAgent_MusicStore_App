// The whole chat screen: session panel, header, message list and input box.
// It owns the conversation state and talks to the backend through lib/api.ts.

"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { PanelLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ThemeToggle } from "@/components/theme-toggle";
import { ApiError, getSamples, getSession, resetSession, streamMessage } from "@/lib/api";
import {
  loadMessages,
  loadThreadId,
  newId,
  saveMessages,
  startNewThread,
} from "@/lib/session-storage";
import type { AgentProgress, Message, SessionInfo, StreamEvent } from "@/lib/types";
import { useBackendStatus } from "@/lib/use-backend-status";
import { ChatInput } from "./chat-input";
import { MessageList } from "./message-list";
import { OfflineBanner } from "./offline-banner";
import { SessionPanel } from "./session-panel";

/**
 * Next.js first draws every page on the server, where localStorage doesn't
 * exist. So we draw an empty frame there, and only start the real chat once
 * the page is running in the browser and can read the saved conversation.
 */
export function Chat() {
  const inBrowser = useSyncExternalStore(
    () => () => {}, // nothing to subscribe to
    () => true,     // value in the browser
    () => false,    // value on the server
  );

  if (!inBrowser) {
    return (
      <div className="flex h-dvh flex-col">
        <Header />
      </div>
    );
  }
  return <ChatApp />;
}

const FORGOTTEN_NOTICE =
  "The demo server restarted or was idle for a while, so the assistant no longer " +
  "remembers the messages above. " +
  "Verify again to see your purchases, or start a new session.";

/**
 * The backend has no history for this conversation, but the browser still
 * shows old messages: add a notice under them. It is saved with the chat, so
 * it stays at this point even after the conversation continues.
 * Only added when there was a real answer (the backend did remember once),
 * and never twice in a row.
 */
function addForgottenNotice(messages: Message[]): Message[] {
  const hadAnswer = messages.some((m) => m.role === "assistant" && !m.error);
  const lastAnswerIndex = messages.findLastIndex((m) => m.role === "assistant" && !m.error);
  const lastNoticeIndex = messages.findLastIndex((m) => m.role === "notice");
  if (!hadAnswer || lastNoticeIndex > lastAnswerIndex) return messages; // nothing new to warn about
  return [...messages, { id: newId(), role: "notice", content: FORGOTTEN_NOTICE }];
}

/** Holds the current conversation ID and swaps it for "New session". */
function ChatApp() {
  const [threadId, setThreadId] = useState(loadThreadId);

  function handleNewSession() {
    // Tell the backend to forget the old conversation. We don't wait for it:
    // even if the server is down, the new ID starts a clean conversation.
    resetSession(threadId).catch(() => {});
    setThreadId(startNewThread(threadId));
  }

  // `key` tells React this is a different conversation when the ID changes:
  // it throws the old <Conversation> away and builds a fresh one, so every
  // piece of state inside (messages, progress, session) starts empty again.
  return <Conversation key={threadId} threadId={threadId} onNewSession={handleNewSession} />;
}

type ConversationProps = {
  threadId: string;
  onNewSession: () => void;
};

function Conversation({ threadId, onNewSession }: ConversationProps) {
  // The function passed to useState runs once, when the chat first appears.
  const [messages, setMessages] = useState<Message[]>(() => loadMessages(threadId));
  // null = idle. While a reply is on its way it holds the plan and the
  // finished steps, which the progress card draws.
  const [progress, setProgress] = useState<AgentProgress | null>(null);
  const pending = progress !== null;

  // What the session panel shows, fetched from the backend.
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [sessionFailed, setSessionFailed] = useState(false);
  const [samples, setSamples] = useState<string[]>([]);
  // Bumped after every answer, which makes the effect below fetch the session
  // again (the answer may have verified you or taught it a new preference).
  const [sessionVersion, setSessionVersion] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);

  // Is the backend reachable? Drives the yellow banner and the panel.
  const backend = useBackendStatus();
  const online = backend.status === "online";

  // Lets us cancel the request if the chat disappears mid-reply.
  // useRef keeps a value between redraws without causing one.
  const abortRef = useRef<AbortController | null>(null);
  useEffect(() => () => abortRef.current?.abort(), []);
  // Set while a reply is on its way: calling it cancels that reply (Stop button).
  const stopRef = useRef<(() => void) | null>(null);

  // Save the conversation whenever it changes, so a refresh restores it.
  useEffect(() => {
    saveMessages(threadId, messages);
  }, [threadId, messages]);

  // Load the session panel's data. `cancelled` ignores a reply that arrives
  // after this chat was replaced (e.g. by New session).
  // It also runs again when the backend comes back online.
  useEffect(() => {
    if (!online) return;
    let cancelled = false;
    getSession(threadId)
      .then((info) => {
        if (cancelled) return;
        setSession(info);
        setSessionFailed(false);
        if (!info.known) setMessages(addForgottenNotice);
      })
      .catch(() => {
        if (!cancelled) setSessionFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [threadId, sessionVersion, online]);

  // The sample questions never change, so fetch them once the backend is up.
  useEffect(() => {
    if (!online) return;
    let cancelled = false;
    getSamples()
      .then((questions) => {
        if (!cancelled) setSamples(questions);
      })
      .catch(() => {}); // the panel simply hides the section
    return () => {
      cancelled = true;
    };
  }, [online]);

  // Called for every event the backend streams (see lib/api.ts).
  function handleEvent(event: StreamEvent) {
    if (event.type === "plan") {
      // A newer, fuller plan: keep the steps already finished.
      setProgress((p) => ({ steps: event.steps, done: p?.done ?? [] }));
    } else if (event.type === "step") {
      setProgress((p) => p && { ...p, done: [...p.done, event.node] });
    }
    // "answer" and "error" are handled by streamMessage's return value / throw.
  }

  /**
   * Ask the backend and add its reply (or an error) to the chat.
   * `addUserMessage` is false on a retry: your question is already shown.
   */
  async function ask(text: string, addUserMessage = true) {
    if (addUserMessage) {
      const userMessage: Message = { id: newId(), role: "user", content: text };
      // Pass a function to setMessages to build on the latest list.
      setMessages((prev) => [...prev, userMessage]);
    }
    setProgress({ steps: [], done: [] }); // shows "Starting…" until the plan arrives

    const controller = new AbortController();
    abortRef.current = controller;
    // Both Stop and closing the chat abort the request; this flag tells them apart.
    let stoppedByUser = false;
    stopRef.current = () => {
      stoppedByUser = true;
      controller.abort();
    };

    // Remember the label of each step as it finishes, for "How I answered".
    const steps: string[] = [];
    function onEvent(event: StreamEvent) {
      if (event.type === "step") steps.push(event.label);
      handleEvent(event);
    }

    let reply: Message;
    try {
      const res = await streamMessage(text, threadId, onEvent, controller.signal);
      reply = {
        id: newId(),
        role: "assistant",
        content: res.answer,
        details: {
          route: res.route,
          steps,
          tools_used: res.tools_used,
          verified: res.verified,
          customer_id: res.customer_id,
        },
      };
      setSessionVersion((v) => v + 1); // refresh the panel
      backend.markOnline(); // it answered, so it's up
    } catch (err) {
      if (controller.signal.aborted && !stoppedByUser) return; // the chat was closed
      let detail: string;
      if (stoppedByUser) {
        detail = "You stopped this reply.";
      } else if (err instanceof ApiError) {
        detail = err.message;
        if (err.status === 0) backend.markOffline(); // show the banner
      } else {
        detail = "Something went wrong.";
      }
      reply = { id: newId(), role: "assistant", content: detail, error: true };
    }

    stopRef.current = null;
    setMessages((prev) => [...prev, reply]);
    setProgress(null);
  }

  function handleSend(text: string) {
    ask(text);
  }

  /** "Try again": drop the error bubble and send the question before it again. */
  function handleRetry() {
    const question = messages.at(-2);
    if (question?.role !== "user") return;
    setMessages((prev) => prev.slice(0, -1));
    ask(question.content, false);
  }

  function handleNewSession() {
    if (messages.length > 0 && !window.confirm("Start a new session? This chat will be cleared.")) {
      return;
    }
    setDrawerOpen(false);
    onNewSession();
  }

  const panel = (
    <SessionPanel
      session={session}
      sessionFailed={sessionFailed || backend.status === "offline"}
      samples={samples}
      busy={pending}
      onAsk={(question) => {
        setDrawerOpen(false); // on phones, close the drawer to show the chat
        handleSend(question);
      }}
      onNewSession={handleNewSession}
    />
  );

  return (
    <div className="flex h-dvh">
      {/* Wide screens (lg = 1024px and up): the panel sits beside the chat. */}
      <aside className="hidden w-72 shrink-0 border-r bg-muted/30 lg:block" aria-label="Session">
        {panel}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          menu={
            // Narrow screens: a button in the header opens the panel as a drawer.
            <Sheet open={drawerOpen} onOpenChange={setDrawerOpen}>
              <SheetTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon"
                    className="-ml-2 lg:hidden"
                    aria-label="Open session panel"
                  />
                }
              >
                <PanelLeft />
              </SheetTrigger>
              <SheetContent side="left" className="w-[85vw] max-w-80 gap-0 p-0">
                <SheetTitle className="border-b px-4 py-4">Session</SheetTitle>
                <div className="min-h-0 flex-1">{panel}</div>
              </SheetContent>
            </Sheet>
          }
        />
        {backend.status === "offline" && <OfflineBanner onCheck={backend.check} />}
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-3xl px-3 py-6 sm:px-4">
            <MessageList
              messages={messages}
              progress={progress}
              onRetry={handleRetry}
              onStop={() => stopRef.current?.()}
            />
          </div>
        </main>
        <footer className="bg-background">
          <div className="mx-auto w-full max-w-3xl px-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:px-4">
            <ChatInput onSend={handleSend} disabled={pending} />
            <p className="mt-2 hidden text-center text-xs text-muted-foreground sm:block">
              Answers come from the store&apos;s catalog and your verified purchases.
            </p>
          </div>
        </footer>
      </div>
    </div>
  );
}

function Header({ menu }: { menu?: React.ReactNode }) {
  return (
    <header className="border-b bg-background">
      <div className="mx-auto flex h-14 w-full max-w-3xl items-center gap-2 px-4">
        {menu}
        <h1 className="truncate text-base font-semibold tracking-tight">Music Store Support</h1>
        <div className="ml-auto">
          <ThemeToggle />
        </div>
      </div>
      <DemoNotice />
    </header>
  );
}

/**
 * A thin line under the title telling visitors this is a demo, so nobody
 * types real personal details, and showing them how to try the account features.
 */
function DemoNotice() {
  return (
    <p className="border-t bg-muted/40 px-4 py-1.5 text-center text-xs text-muted-foreground">
      <span className="font-medium text-foreground">Demo</span> on fictional sample data. To see
      purchases, verify with any customer ID from 1 to 59.
    </p>
  );
}
