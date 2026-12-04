// The live progress card shown while the agents work on a reply.
// It replaces the old "thinking" dots: a bar that fills up, and a checklist
// of steps with a tick for each finished one and a spinner on the current one.

"use client"; // uses a timer for the "taking longer" hint

import { useEffect, useState } from "react";
import { Check, Circle, LoaderCircle, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Progress, ProgressLabel, ProgressValue } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import type { AgentProgress as AgentProgressData } from "@/lib/types";
import { AssistantIcon } from "./chat-message";

const SLOW_AFTER_MS = 20_000; // when to say "taking longer than usual"
const MIN_STEPS = 4; // shortest full path: identity, routing, one agent, compose

type Props = {
  progress: AgentProgressData; // named differently so it does not clash with the component name
  onStop: () => void;
};

export function AgentProgress({ progress, onStop }: Props) {
  const { steps, done } = progress;

  // This card exists only while a reply is on its way, so a timer started
  // when it appears measures how long the reply is taking.
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer); // the card closed first: cancel the timer
  }, []);

  // How many of the planned steps have finished.
  const finished = steps.filter((s) => done.includes(s.node)).length;
  // At first the backend only knows 2 steps (identity check, routing); the
  // rest is added once the supervisor picks a route. Every full plan has at
  // least 4 steps, so we divide by at least 4. Otherwise the bar would hit
  // 100% after routing and then jump back to 50%.
  const total = Math.max(steps.length, MIN_STEPS);
  const percent = Math.round((finished / total) * 100);

  // The step being worked on now is the first one not yet finished.
  const current = steps.find((s) => !done.includes(s.node));

  return (
    <div className="flex gap-3">
      <AssistantIcon />
      <div className="w-full max-w-sm rounded-2xl rounded-tl-md bg-muted px-4 py-3">
        <Progress value={percent} className="gap-2">
          <ProgressLabel className="text-[13px]">
            {current ? current.label : "Starting…"}
          </ProgressLabel>
          <ProgressValue className="text-[13px]" />
        </Progress>

        {/* role="status" + aria-live: screen readers announce each change. */}
        <ol className="mt-3 space-y-1.5" role="status" aria-live="polite">
          {steps.map((step) => {
            const isDone = done.includes(step.node);
            const isCurrent = step.node === current?.node;
            return (
              <li
                key={step.node}
                className={cn(
                  "flex items-center gap-2 text-[13px]",
                  isDone && "text-foreground",
                  isCurrent && "font-medium text-foreground",
                  !isDone && !isCurrent && "text-muted-foreground",
                )}
              >
                <StepIcon state={isDone ? "done" : isCurrent ? "current" : "todo"} />
                <span>{step.label}</span>
                <span className="sr-only">
                  {isDone ? "(done)" : isCurrent ? "(in progress)" : "(waiting)"}
                </span>
              </li>
            );
          })}
        </ol>

        <div className="mt-3 flex items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground" aria-live="polite">
            {slow ? "Taking longer than usual…" : ""}
          </p>
          <Button variant="ghost" size="xs" onClick={onStop} className="-mr-1.5 text-muted-foreground">
            <Square className="fill-current" />
            Stop
          </Button>
        </div>
      </div>
    </div>
  );
}

function StepIcon({ state }: { state: "done" | "current" | "todo" }) {
  if (state === "done") {
    return (
      <span className="flex size-4 items-center justify-center rounded-full bg-primary text-primary-foreground">
        <Check className="size-3" strokeWidth={3} />
      </span>
    );
  }
  if (state === "current") {
    return (
      <LoaderCircle className="size-4 animate-spin text-primary motion-reduce:animate-none" />
    );
  }
  return <Circle className="size-4 text-muted-foreground/50" />;
}
