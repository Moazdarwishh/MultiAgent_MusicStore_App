#!/usr/bin/env bash
# First-time setup: installs everything the backend and frontend need.
# Safe to run again: it skips what is already there.
#
#   ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"   # run from this folder, wherever it was called from

# ---------- Backend (Python) ----------
# Find a Python that is 3.10 or newer (macOS's default python3 can be older).
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PYTHON="$candidate"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "Python 3.10+ is needed. Install it, e.g.: brew install python@3.11" >&2
  exit 1
fi

echo "==> Backend: using $("$PYTHON" --version)"
if [ ! -d backend/.venv ]; then
  "$PYTHON" -m venv backend/.venv
fi
backend/.venv/bin/pip install --quiet --upgrade pip
backend/.venv/bin/pip install --quiet -r backend/requirements.txt

if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  echo "    Created backend/.env: add your GROQ_API_KEY to it before chatting."
fi

# ---------- Frontend (Node.js) ----------
if ! command -v npm >/dev/null 2>&1; then
  echo "Node.js is needed for the frontend. Install it, e.g.: brew install node" >&2
  exit 1
fi
echo "==> Frontend: using Node $(node --version)"
(cd frontend && npm install --no-fund --no-audit)

if [ ! -f frontend/.env.local ]; then
  cp frontend/.env.example frontend/.env.local
  echo "    Created frontend/.env.local"
fi

echo
echo "Setup done. Start the app with: ./dev.sh"
