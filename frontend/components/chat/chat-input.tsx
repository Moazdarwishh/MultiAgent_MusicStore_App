// The message box and send button. Enter sends; Shift+Enter adds a new line.

"use client"; // needs the browser: it reacts to typing and key presses

import { useEffect, useRef, useState } from "react";
import { ArrowUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

const MAX_LENGTH = 2000; // same limit as ChatRequest.message in the backend
const SHOW_COUNT_FROM = 1800; // only show the counter when you get close

type Props = {
  onSend: (text: string) => void;
  disabled: boolean; // true while a reply is on its way
};

export function ChatInput({ onSend, disabled }: Props) {
  // useState keeps a value between redraws. `text` is the value,
  // `setText` changes it and makes React redraw the box.
  const [text, setText] = useState("");
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const canSend = text.trim().length > 0 && !disabled;

  // Put the cursor back in the box when a reply has arrived.
  useEffect(() => {
    if (!disabled) boxRef.current?.focus();
  }, [disabled]);

  function submit() {
    if (!canSend) return;
    onSend(text.trim());
    setText("");
  }

  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault(); // stop the browser from reloading the page
          submit();
        }}
        className="flex items-end gap-2 rounded-2xl border bg-background p-2 shadow-sm focus-within:ring-3 focus-within:ring-ring/30"
      >
        <label htmlFor="chat-input" className="sr-only">
          Message
        </label>
        <Textarea
          id="chat-input"
          ref={boxRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // isComposing: don't send while typing with an input method (e.g. Arabic, Japanese).
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder="Ask about music or your purchases…"
          maxLength={MAX_LENGTH}
          rows={1}
          // overflow-x-hidden: text wraps onto new lines, so the box never needs
          // to scroll sideways. Safari showed an empty horizontal scrollbar here.
          className="max-h-40 min-h-10 resize-none overflow-x-hidden border-0 bg-transparent px-2 py-2 text-base shadow-none focus-visible:ring-0 dark:bg-transparent"
        />
        <Button
          type="submit"
          size="icon-lg"
          disabled={!canSend}
          aria-label="Send message"
          className="rounded-xl"
        >
          <ArrowUp className="size-5" />
        </Button>
      </form>
      {text.length >= SHOW_COUNT_FROM && (
        <p
          className={`mt-1 text-right text-xs tabular-nums ${text.length >= MAX_LENGTH ? "text-destructive" : "text-muted-foreground"}`}
          aria-live="polite"
        >
          {text.length} / {MAX_LENGTH}
        </p>
      )}
    </>
  );
}
