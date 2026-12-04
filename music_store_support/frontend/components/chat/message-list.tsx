// The scrolling list of bubbles, the live progress card while the agents
// work, and the welcome message shown before the first question.

"use client"; // needs the browser: it scrolls the page when messages change

import { useEffect, useRef } from "react";
import { Music2 } from "lucide-react";
import type { AgentProgress as AgentProgressData, Message } from "@/lib/types";
import { AgentProgress } from "./agent-progress";
import { ChatMessage } from "./chat-message";

type Props = {
  messages: Message[];
  progress: AgentProgressData | null; // set while a reply is on its way
  onRetry: () => void; // send the last question again after a failure
  onStop: () => void;  // cancel the reply on its way
};

export function MessageList({ messages, progress, onRetry, onStop }: Props) {
  // A ref points at a real element on the page, here an empty div at the end
  // of the list, so we can scroll it into view.
  const endRef = useRef<HTMLDivElement>(null);

  // useEffect runs after React has drawn the page. The list in [...] says
  // when to run it again: whenever messages or progress change.
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, progress]);

  if (messages.length === 0 && !progress) return <Welcome />;

  // "Try again" is offered only on the last bubble, when it is an error that
  // follows your question. Retrying an older failure would mix up the order.
  const last = messages.at(-1);
  const canRetry =
    !progress && last?.error === true && messages.at(-2)?.role === "user";

  return (
    <div className="flex flex-col gap-5">
      {messages.map((m) => (
        // `key` lets React tell the bubbles apart when the list changes.
        <ChatMessage key={m.id} message={m} onRetry={canRetry && m === last ? onRetry : undefined} />
      ))}
      {progress && <AgentProgress progress={progress} onStop={onStop} />}
      <div ref={endRef} />
    </div>
  );
}

function Welcome() {
  return (
    <div className="flex flex-col items-center px-4 pt-16 text-center sm:pt-24">
      <div className="mb-5 flex size-14 items-center justify-center rounded-2xl bg-primary text-primary-foreground">
        <Music2 className="size-7" />
      </div>
      <h2 className="text-2xl font-semibold tracking-tight">How can I help?</h2>
      <p className="mt-2 max-w-md text-muted-foreground">
        Ask about artists, albums, songs or genres. To see your purchases, tell me your
        customer ID, email or phone number.
      </p>
    </div>
  );
}
