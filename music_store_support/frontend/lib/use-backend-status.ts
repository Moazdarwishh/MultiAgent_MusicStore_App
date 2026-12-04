// A custom hook: is the FastAPI backend reachable?
//
// A "hook" is a function starting with `use` that bundles state and effects
// so any component can reuse them. This one asks GET /api/health when the
// page opens, and while the backend is down it asks again every few seconds,
// so the page notices by itself when you start the server.

import { useCallback, useEffect, useState } from "react";
import { checkHealth } from "./api";

export type BackendStatus = "checking" | "online" | "offline";

const RETRY_EVERY_MS = 5000;

export function useBackendStatus() {
  const [status, setStatus] = useState<BackendStatus>("checking");

  // useCallback keeps the same function between redraws, so the effects
  // below don't restart every time the component redraws.
  const check = useCallback(async () => {
    try {
      await checkHealth();
      setStatus("online");
    } catch {
      setStatus("offline");
    }
  }, []);

  // Check once when the page opens. `cancelled` ignores a reply that arrives
  // after the page has moved on.
  useEffect(() => {
    let cancelled = false;
    checkHealth()
      .then(() => {
        if (!cancelled) setStatus("online");
      })
      .catch(() => {
        if (!cancelled) setStatus("offline");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // While offline, keep checking. The cleanup stops the timer once we're back.
  useEffect(() => {
    if (status !== "offline") return;
    const timer = setInterval(check, RETRY_EVERY_MS);
    return () => clearInterval(timer);
  }, [status, check]);

  // Other code can report what it saw: a failed or successful request.
  const markOffline = useCallback(() => setStatus("offline"), []);
  const markOnline = useCallback(() => setStatus("online"), []);

  return { status, check, markOffline, markOnline };
}
