#!/usr/bin/env bash
# Starts the backend (FastAPI) and frontend (Next.js) together.
# Press Ctrl+C once to stop both.
#
#   ./dev.sh
#   BACKEND_PORT=8001 FRONTEND_PORT=3001 ./dev.sh    # other ports
set -euo pipefail
cd "$(dirname "$0")"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

# ---------- Checks ----------
if [ ! -x backend/.venv/bin/uvicorn ] || [ ! -d frontend/node_modules ]; then
  echo "Not set up yet. Run ./setup.sh first." >&2
  exit 1
fi
# Next.js allows one dev server per folder, and holds this lock file while it runs.
if lsof frontend/.next/dev/lock >/dev/null 2>&1; then
  echo "The frontend is already running from another terminal:" >&2
  echo "  $(sed -n 's/.*"appUrl":"\([^"]*\)".*/\1/p' frontend/.next/dev/lock)" >&2
  echo "Stop it there (Ctrl+C), then run ./dev.sh again." >&2
  exit 1
fi
for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if lsof -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use (is the app already running?)." >&2
    echo "Stop that program, or pick other ports, e.g.: BACKEND_PORT=8001 FRONTEND_PORT=3001 ./dev.sh" >&2
    exit 1
  fi
done

# ---------- Start both ----------
# `&` runs each server in the background so this script can start the other.
# `exec` makes the server replace its subshell, so stopping it stops the server.
# The env vars tell each side where the other one is.
(
  cd backend
  FRONTEND_ORIGIN="http://localhost:$FRONTEND_PORT" \
    exec .venv/bin/uvicorn api.main:app --reload --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

(
  cd frontend
  NEXT_PUBLIC_API_URL="http://localhost:$BACKEND_PORT" \
    exec node_modules/.bin/next dev --port "$FRONTEND_PORT"
) &
FRONTEND_PID=$!

# On Ctrl+C, or when this script ends for any reason, stop both servers.
cleanup() {
  trap - INT TERM EXIT
  echo
  echo "Stopping..."
  kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "Backend:  http://localhost:$BACKEND_PORT/docs"
echo "Frontend: http://localhost:$FRONTEND_PORT   <- open this one"
echo "Press Ctrl+C to stop both."

# Keep running while both servers are alive. If one crashes, stop the other
# too, rather than leaving half the app running.
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 1
done
echo "A server stopped unexpectedly; see the messages above." >&2
exit 1
