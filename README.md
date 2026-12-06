# Music Store Support: a multi-agent customer support assistant

A support assistant for a digital music store, built with LangGraph agents, a
FastAPI backend and a Next.js chat interface. Customers can ask about the
catalog, verify their identity and look up their own purchase history. A
supervisor agent routes each question to the right specialist.

**Live demo:** https://multi-agent-music-store-app.vercel.app

![Chat interface](docs/screenshots/chat.png)

<p>
  <img src="docs/screenshots/answer-details.png" alt="How I answered panel" width="64%" align="top">
  <img src="docs/screenshots/mobile.png" alt="Mobile layout" width="30%" align="top">
</p>

## Try it

The demo runs on the Chinook sample database, so all customers and purchases
are fictional. Some messages to start with:

1. `Do you have any albums by Metallica?`
2. `My email is luisg@embraer.com.br`, which verifies you as customer #1
3. `How much was my most recent purchase?`
4. `I like jazz. List some songs that match my preferences.`

You can also verify with any customer ID from 1 to 59. Asking about another
customer's purchases is refused.

**Notes on the demo**

- The backend is on a free hosting plan and sleeps after 15 minutes without
  traffic. The first request after that can take up to a minute.
- Conversations are reset whenever the server sleeps or is redeployed.
- Usage is rate limited (10 messages per minute and 100 per day per visitor),
  and the LLM provider's free tier allows only a few answers per minute in
  total. If a reply fails, wait a moment and try again.

## Features

**Agents**

- **Supervisor routing.** Each message is classified as `music`, `invoice`,
  `both` or `unclear` using structured output.
- **Music catalog agent.** Albums, tracks, genre recommendations and song
  search, all queried from the database.
- **Invoice agent.** Purchase history, most recent purchase, highest-priced
  tracks and the customer's support representative.
- **Customer verification.** A customer ID, email or phone number is extracted
  from the message and matched against the database.
- **Customer-scoped tools.** The invoice tools are created for the verified
  customer and take no customer ID as input, so a prompt cannot make the agent
  read another customer's records.
- **Human in the loop.** A billing question asked before verification is held
  until the customer verifies, then answered.
- **Preference memory.** Favorite genres, artists and songs are remembered and
  used for requests like "songs that match my preferences".

**Chat interface**

- Live progress for each agent step, streamed with Server-Sent Events.
- Markdown answers with an expandable "How I answered" panel showing the
  route, steps and database tools used.
- Session panel with verification status, saved preferences and sample
  questions; a slide-out drawer on mobile.
- Retry and stop controls, an offline banner that reconnects automatically,
  and light and dark themes.

## Tech stack

| Area | Tools |
|---|---|
| Agents | LangGraph, LangChain, Groq (`openai/gpt-oss-120b`) |
| Backend | Python 3.11, FastAPI, Pydantic, SQLite, slowapi |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, shadcn/ui |
| Hosting | Vercel (frontend), Render with Docker (backend) |

## Deployment

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| V["Vercel<br/>Next.js frontend"]
    U -->|"API calls (JSON, SSE)"| R["Render<br/>FastAPI in Docker"]
    R --> G["Groq<br/>LLM API"]
    R --- C[("chinook.db<br/>store data")]
    R --- M[("memory.db<br/>conversations")]
```

| Part | Where it runs | Notes |
|---|---|---|
| Frontend | Vercel (Hobby) | Built from `frontend/` and served from Vercel's CDN. `NEXT_PUBLIC_API_URL` points to the backend. |
| Backend | Render (free web service) | Built from `backend/Dockerfile`. Health check on `/api/health`. |
| LLM | Groq | The API key is stored only as a Render environment variable. |

Both services deploy automatically when `main` is pushed. Render only redeploys
when files in `backend/` change.

Production settings on the backend:

- **CORS.** Only the Vercel site and `localhost:3000` may call the API
  (`FRONTEND_ORIGIN`).
- **Rate limiting.** Per-IP limits per minute and per day, plus a daily limit
  for all visitors together, so the demo can't exhaust the LLM quota.
- **Data retention.** Conversations unused for 7 days are deleted. On the free
  plan the disk is temporary anyway, so `memory.db` starts empty after each
  restart.
- **Errors.** Visitors see a short, generic message; details are written to the
  server logs.
- **Model fallback.** When the main model reaches Groq's rate limit, requests
  switch to the smaller `gpt-oss-20b`, which has its own quota. If both are
  limited, visitors are told the demo is at its usage limit.

## Architecture

```
 Browser                     Next.js                         FastAPI
┌──────────────┐  page    ┌──────────────────────┐  JSON /  ┌──────────────────────┐
│ chat UI      │ <─────── │ app/, components/    │  SSE     │ api/  routes, schema │
│ localStorage │          │ lib/api.ts ──────────┼────────> │ graph/ LangGraph     │
└──────────────┘          └──────────────────────┘          │ agents/ tools/       │
                                                            │ chinook.db (SQLite)  │
                                                            └──────────┬───────────┘
                                                                       │
                                                                   Groq LLMs
```

The frontend never accesses the database or the LLM directly. All requests go
through the API client in `frontend/lib/api.ts`.

### Agents

- **Supervisor** (`agents/supervisor.py`) returns a structured
  `RoutingDecision` (`route` and `needs_invoice_data`).
- **Verifier** (`agents/verifier.py`) extracts identity fields into a Pydantic
  model and maps them to a `CustomerId`: an exact match for an ID, a
  case-insensitive match for an email, and a digits-only suffix match for a
  phone number, so country codes and formatting don't matter.
- **Music and invoice agents** are LangGraph ReAct agents
  (`create_react_agent`). The invoice agent receives tools built by
  `make_invoice_tools(customer_id)`, with the ID fixed from the verified
  session.
- **Memory agent** (`agents/memory_agent.py`) extracts music preferences from
  each message.

### Workflow

```
START → ingest → supervisor → (conditional routing) → … → compose → END
```

- **ingest** updates memory and tries to verify the customer from the message.
- **supervisor** sets the route, and resumes a held billing question once the
  customer is verified.
- **Routing:**
  - `music` → music → compose
  - `invoice` → invoice_gate → `invoice` if verified, otherwise `verify_request`
  - `both` → music → invoice_gate → (`invoice` | `verify_request`)
  - `unclear` → clarify
- **compose** merges the partial answers into one reply.

`/api/chat/stream` runs the same graph with `stream_mode="updates"` and sends
one event per finished node, which drives the progress display.

### Memory

Everything the assistant remembers is stored in `backend/memory.db`, separate
from the store data in `chinook.db`.

| What | Where in memory.db | Kept until |
|---|---|---|
| Conversation state: messages, verification, held questions | LangGraph `SqliteSaver` tables (`checkpoints`, `writes`) | New session, or 7 days without use |
| Preferences of a verified customer | `memory` table, key `customer:<id>` | 7 days without changes (shared by all their sessions) |
| Preferences given before verifying | `memory` table, key `session:<thread_id>` | Verification (moved to the customer) or new session |
| Recently explored artist or genre | `memory` table, namespace `explored` | New session |

Locally, a backend restart keeps everything. Old data is deleted at startup
and once a day after `MEMORY_RETENTION_DAYS` days (default 7; `0` keeps
everything). To wipe all memory, stop the backend and delete `memory.db` and
any `memory.db-wal` / `memory.db-shm` files. The file contains conversations
and is excluded from git.

For a production system with a persistent disk, a server database such as
Postgres would be the better choice; LangGraph provides a matching
`PostgresSaver`.

## Running locally

Requirements: Python 3.10+, Node.js 20+ and a free Groq API key
(https://console.groq.com/keys).

```bash
git clone https://github.com/Moazdarwishh/MultiAgent_MusicStore_App.git
cd MultiAgent_MusicStore_App
./setup.sh
```

`setup.sh` can be run more than once. It:

- creates `backend/.venv` and installs the Python packages
- runs `npm install` for the frontend
- creates `backend/.env` and `frontend/.env.local` from their `.env.example`
  files

Add your key to `backend/.env`:

```
GROQ_API_KEY=gsk_...
```

Start both servers:

```bash
./dev.sh
```

Open http://localhost:3000. Press `Ctrl+C` to stop both servers. Use
`localhost` rather than your network IP, because the backend only accepts
requests from the origins in `FRONTEND_ORIGIN`.

The interactive API documentation is at http://localhost:8000/docs.

`chinook.db` is included in the repository. If it is missing, the backend
downloads the official Chinook SQL script and builds it on first start.

<details>
<summary>Running the two servers separately</summary>

```bash
cd backend
source .venv/bin/activate
uvicorn api.main:app --reload
```

```bash
cd frontend
npm run dev
```

</details>

<details>
<summary>Running the backend in Docker</summary>

This is the same image Render deploys. With
[Docker](https://www.docker.com/products/docker-desktop/) installed:

```bash
cd backend
docker build -t music-store-api .
docker run --rm --env-file .env -p 8000:8000 music-store-api
```

The container runs uvicorn without `--reload`, listens on `$PORT` (8000 if
unset) and reads client IP addresses from the proxy headers for rate limiting.
`.env` is passed in at run time and never copied into the image (see
`backend/.dockerignore`).

</details>

## Configuration

All backend settings are in `backend/utils/config.py`. Each is read from
`backend/.env` and has a default. For example:

```bash
LLM_MODEL=openai/gpt-oss-120b          # main Groq model
LLM_FALLBACK_MODEL=openai/gpt-oss-20b    # used on rate limits and failed tool calls
LLM_TEMPERATURE=0
FRONTEND_ORIGIN=http://localhost:3000  # allowed origins (CORS), comma-separated
RATE_LIMIT_PER_MINUTE=10               # per visitor IP
RATE_LIMIT_PER_DAY=100                 # per visitor IP
RATE_LIMIT_TOTAL_PER_DAY=1000          # all visitors together
MEMORY_RETENTION_DAYS=7                # delete chats unused for 7 days (0 = keep)
DB_PATH=/data/chinook.db               # custom database location
MEMORY_DB_PATH=/data/memory.db         # custom memory location
MUSIC_MAX_ROWS=50
SAMPLE_QUESTIONS=First question||Second question
```

The frontend has one setting, `NEXT_PUBLIC_API_URL` in `frontend/.env.local`
(default `http://localhost:8000`). It is included at build time, so changing it
in production requires a redeploy.

To use other ports: `BACKEND_PORT=8001 FRONTEND_PORT=3001 ./dev.sh`.

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Returns `{"status": "ok"}` when the server is up |
| `POST` | `/api/chat` | `{message, thread_id}` → the complete answer |
| `POST` | `/api/chat/stream` | Same input; streams `plan`, `step`, `answer` or `error` events (SSE) |
| `GET` | `/api/session/{thread_id}` | Verification status, customer ID and preferences |
| `POST` | `/api/session/{thread_id}/reset` | Deletes a conversation |
| `GET` | `/api/samples` | Sample questions for the interface |

A `thread_id` is any string. The frontend generates a random one per
conversation and stores it in localStorage.

## Project structure

```
.
├── setup.sh                  # first-time install
├── dev.sh                    # start backend and frontend together
├── docs/screenshots/         # images used in this README
├── notebooks/
│   └── Music_Store_System.ipynb  # original notebook version
│
├── backend/
│   ├── Dockerfile            # production image (used by Render)
│   ├── requirements.in       # direct dependencies (edit this one)
│   ├── requirements.txt      # pinned versions of everything (generated)
│   ├── .env.example          # copy to .env and add GROQ_API_KEY
│   ├── chinook.db            # sample store data
│   ├── api/
│   │   ├── main.py           # app setup: startup, CORS, rate limits, cleanup
│   │   ├── routes.py         # /api endpoints
│   │   ├── schemas.py        # request and response models
│   │   ├── rate_limit.py     # per-visitor and global limits
│   │   └── streaming.py      # graph steps → Server-Sent Events
│   ├── graph/
│   │   ├── state.py          # SupportState schema
│   │   └── workflow.py       # nodes, edges, routing, checkpointer
│   ├── agents/
│   │   ├── supervisor.py     # router (structured output)
│   │   ├── verifier.py       # identity extraction and lookup
│   │   ├── music_agent.py    # ReAct agent over the music tools
│   │   ├── invoice_agent.py  # ReAct agent over the customer-scoped tools
│   │   └── memory_agent.py   # preference extraction
│   ├── tools/
│   │   ├── music_tools.py
│   │   └── invoice_tools.py  # make_invoice_tools(customer_id)
│   ├── database/
│   │   ├── setup_db.py       # builds chinook.db if missing
│   │   ├── db.py             # parameterized SQLite helpers
│   │   └── memory_db.py      # checkpointer, preferences, cleanup
│   └── utils/
│       └── config.py         # settings read from .env
│
└── frontend/
    ├── .env.example          # copy to .env.local
    ├── app/                  # layout, page, global styles
    ├── components/
    │   ├── chat/             # chat screen components
    │   ├── ui/               # shadcn/ui components
    │   └── theme-toggle.tsx
    └── lib/                  # API client, types, storage, theme
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `Address already in use` | Another copy is running. Stop it, or use other ports (see Configuration). |
| `./dev.sh` says the frontend is already running | Stop the `npm run dev` running in another terminal. |
| "Can't reach the server" banner | Start the backend. The page reconnects automatically. |
| Requests fail when opened via `192.168.x.x:3000` | Use `http://localhost:3000`, or add that address to `FRONTEND_ORIGIN`. |
| Answers fail with `model_not_found` | Groq retired the model. Set `LLM_MODEL` to a current one from https://console.groq.com/docs/models. |
| `npm` fails with `EACCES` | Fix the npm cache owner: `sudo chown -R $(id -u):$(id -g) ~/.npm` |
