// One chat bubble. User messages sit on the right; the assistant's on the
// left with a small icon. Error bubbles are tinted red.
//
// A component is a function that takes "props" (its inputs) and returns what
// to draw. The HTML-like syntax is called JSX; `className` is HTML's `class`.

import { CircleAlert, Info, Music2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Message } from "@/lib/types";
import { AnswerDetails } from "./answer-details";
import { Markdown } from "./markdown";

type Props = {
  message: Message;
  onRetry?: () => void; // given only to a failed reply that can be sent again
};

export function ChatMessage({ message, onRetry }: Props) {
  if (message.role === "notice") return <Notice text={message.content} />;
  const isUser = message.role === "user";

  return (
    <div className={cn("flex gap-3", isUser && "justify-end")}>
      {!isUser && <AssistantIcon error={message.error} />}

      {/* The column holds the bubble and, under it, the "How I answered" toggle. */}
      <div className={cn("flex min-w-0 max-w-[90%] flex-col sm:max-w-[85%]", isUser ? "items-end" : "items-start")}>
        <div
          className={cn(
            "max-w-full rounded-2xl px-4 py-2.5 text-[15px] leading-relaxed break-words",
            isUser && "rounded-br-md bg-primary text-primary-foreground",
            !isUser && !message.error && "rounded-tl-md bg-muted text-foreground",
            message.error && "rounded-tl-md bg-destructive/10 text-destructive",
          )}
        >
          {/* Only the assistant writes Markdown. Your own text and error messages
              are shown exactly as typed (pre-wrap keeps their line breaks). */}
          {isUser || message.error ? (
            <p className="whitespace-pre-wrap">{message.content}</p>
          ) : (
            <Markdown>{message.content}</Markdown>
          )}
        </div>
        {message.details && <AnswerDetails details={message.details} />}
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry} className="mt-2">
            <RotateCcw />
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}

/** A line from the app itself, between two rules, e.g. after a memory loss. */
function Notice({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-3 py-1 text-xs text-muted-foreground" role="note">
      <div className="h-px flex-1 bg-border" />
      <p className="flex max-w-md items-start gap-1.5 text-center leading-relaxed">
        <Info className="mt-px size-3.5 shrink-0" />
        <span>{text}</span>
      </p>
      <div className="h-px flex-1 bg-border" />
    </div>
  );
}

export function AssistantIcon({ error = false }: { error?: boolean }) {
  return (
    <div
      className={cn(
        "flex size-8 shrink-0 items-center justify-center rounded-full",
        error ? "bg-destructive/10 text-destructive" : "bg-primary text-primary-foreground",
      )}
      aria-hidden
    >
      {error ? <CircleAlert className="size-4" /> : <Music2 className="size-4" />}
    </div>
  );
}
