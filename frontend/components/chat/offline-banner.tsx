// A yellow notice at the top of the chat while the backend can't be reached.
// It disappears by itself once the server answers again. Developers see how
// to start the backend; visitors of the live demo see that it's waking up.

"use client";

import { useState } from "react";
import { RefreshCw, ServerOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { API_URL, IS_DEV } from "@/lib/api";

export function OfflineBanner({ onCheck }: { onCheck: () => Promise<void> }) {
  const [checking, setChecking] = useState(false);

  async function handleCheck() {
    setChecking(true);
    await onCheck();
    setChecking(false);
  }

  return (
    <div
      role="alert"
      className="border-b border-amber-300/60 bg-amber-50 text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-100"
    >
      <div className="mx-auto flex w-full max-w-3xl items-start gap-3 px-4 py-3 text-sm">
        <ServerOff className="mt-0.5 size-4 shrink-0" />
        <div className="min-w-0 flex-1">
          {IS_DEV ? (
            <>
              <p className="font-medium">Can&apos;t reach the server at {API_URL}</p>
              <p className="mt-0.5 text-amber-900/80 dark:text-amber-100/70">
                Start the backend with <code className="font-mono text-[0.9em]">./dev.sh</code>.
                This page reconnects automatically.
              </p>
            </>
          ) : (
            <>
              <p className="font-medium">The server is waking up</p>
              <p className="mt-0.5 text-amber-900/80 dark:text-amber-100/70">
                This free demo sleeps when nobody is using it, and can take up to a minute
                to start. This page reconnects automatically.
              </p>
            </>
          )}
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={handleCheck}
          disabled={checking}
          className="shrink-0 border-amber-300 bg-transparent hover:bg-amber-100 dark:border-amber-500/40 dark:hover:bg-amber-900/40"
        >
          <RefreshCw className={checking ? "animate-spin" : undefined} />
          Check again
        </Button>
      </div>
    </div>
  );
}
