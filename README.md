# 🎵 Music Store Customer Support: Multi-Agent System

A customer support assistant for a digital music store. A **FastAPI** backend
runs a team of **LangGraph** agents over the SQLite **Chinook** database, and a
**Next.js** chat app shows their work live. The agents run on free Groq-hosted
models.

The assistant routes each question to the right specialist agent. It verifies
customers before showing private billing data, and it remembers music
preferences. It also picks a parked question back up once the customer has
verified.

---

## ✨ Features

**Agents (backend)**

- **Supervisor routing:** an LLM classifies every message as `music`,
  `invoice`, `both` or `unclear`.
- **Music catalog agent:** albums, tracks, genre recommendations and song
  search, all read from the database.
- **Invoice agent:** purchase history, most recent purchase, highest-priced
  tracks and the customer's support representative.
- **Customer verification:** maps a customer ID, email or phone number to a
  real `CustomerId`, using LLM structured extraction plus a database lookup.
- **Locked invoice tools:** the invoice tools are built for the verified
  customer only. The AI cannot choose whose invoices to read, so no message
  can reach another customer's data.
- **Human-in-the-loop:** a billing question asked before verification is
  parked. The app asks for an ID, then answers the parked question once the
  customer verifies.
- **Preference memory:** remembers favorite genre and artist and liked songs,
  and uses them for requests like "songs that match my preferences".
- **Persistent memory:** conversations, verification and preferences are saved
  in SQLite (`memory.db`), so they survive a server restart.

**Chat app (frontend)**

- **Live progress bar:** shows each agent step as it runs (streamed with
  Server-Sent Events).
- **Formatted answers:** Markdown, including tables, with a collapsible
  **"How I answered"** panel listing the route, steps and database tools.
- **Session panel:** verification badge, saved preferences, sample questions
  and **New session**. It becomes a slide-out drawer on phones.
- **Failure handling:** a "Try again" button on failed replies, a **Stop**
  button, a backend-offline banner that reconnects by itself, and a character
  counter.
- **Light/dark mode** that follows your system or a saved choice. Layout works
  on phones.

---

## 🏗 Architecture

```
 Browser                     Next.js (port 3000)             FastAPI (port 8000)
┌──────────────┐  page    ┌──────────────────────┐  JSON /  ┌──────────────────────┐
│ chat UI      │ <─────── │ app/, components/    │  SSE     │ api/  routes, schema │
│ localStorage │          │ lib/api.ts ──────────┼────────> │ graph/ LangGraph     │
└──────────────┘          └──────────────────────┘          │ agents/ tools/       │
                                                            │ chinook.db (SQLite)  │
                                                            └──────────┬───────────┘
                                                                       │
                                                                   Groq LLMs
```

The frontend never talks to the database or the LLM. Everything goes through
the API in `frontend/lib/api.ts`.

---

## 🚀 Setup and run

You need **Python 3.10+**, **Node.js 20+** and a free **Groq API key**
(https://console.groq.com/keys).

```bash
git clone https://github.com/Moazdarwishh/Music_Store_MultiAgent_System.git
cd Music_Store_MultiAgent_System
./setup.sh
```

`setup.sh` does the following, and is safe to run again:

- creates `backend/.venv` and installs the Python packages
- runs `npm install` for the frontend
- creates `backend/.env` and `frontend/.env.local` from their `.env.example`
  files

Then put your key in `backend/.env`:

```
GROQ_API_KEY=gsk_...
```

Start both servers:

```bash
./dev.sh
```

Open **http://localhost:3000** and press `Ctrl+C` to stop both servers. Use
`localhost`, not your network IP: the backend only accepts requests from the
addresses in `FRONTEND_ORIGIN`.

<details>
<summary>Running the two servers by hand (two terminals)</summary>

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

The API documentation, where you can try every endpoint, is at
**http://localhost:8000/docs**.

`chinook.db` is included. If it is missing, the backend downloads the official
Chinook SQL script and builds it on first start.

<details>
<summary>Running the backend in Docker (as in production)</summary>

`backend/Dockerfile` builds the backend into an image that runs the same on any
machine; hosting services such as Render use it to deploy. With
[Docker](https://www.docker.com/products/docker-desktop/) installed:

```bash
cd backend
docker build -t music-store-api .
docker run --rm --env-file .env -p 8000:8000 music-store-api
```

It starts uvicorn in production mode: no `--reload`, listening on the port in
`$PORT` (8000 if unset), and reading visitors' real IP addresses from the
host's proxy headers for rate limiting. `.env` is passed in when the container
starts and is never copied into the image (see `backend/.dockerignore`).

</details>

---

## 📁 Project structure

```
.
├── README.md
├── setup.sh                  # first-time install
├── dev.sh                    # start backend + frontend together
├── notebooks/
│   └── Music_Store_System.ipynb  # the notebook version of the project
│
├── backend/
│   ├── Dockerfile            # production image (used by Render)
│   ├── requirements.in       # packages we use directly (edit this one)
│   ├── requirements.txt      # exact versions of everything (generated, installed by setup.sh/Docker)
│   ├── .env.example          # copy to .env and add GROQ_API_KEY
│   ├── chinook.db            # sample store data (read by the agents)
│   ├── memory.db             # saved conversations + preferences (created on start, not in git)
│   ├── api/
│   │   ├── main.py           # FastAPI app: startup, CORS, health check
│   │   ├── routes.py         # the /api endpoints
│   │   ├── schemas.py        # Pydantic request/response models
│   │   └── streaming.py      # turns graph steps into Server-Sent Events
│   ├── graph/
│   │   ├── state.py          # SupportState schema
│   │   └── workflow.py       # nodes, edges, routing, checkpointer
│   ├── agents/
│   │   ├── supervisor.py     # LLM router (structured output)
│   │   ├── verifier.py       # identity extraction + database mapping
│   │   ├── music_agent.py    # ReAct agent over the music tools
│   │   ├── invoice_agent.py  # ReAct agent over the locked invoice tools
│   │   └── memory_agent.py   # preference extraction + memory store
│   ├── tools/
│   │   ├── music_tools.py
│   │   └── invoice_tools.py  # make_invoice_tools(customer_id)
│   ├── database/
│   │   ├── setup_db.py       # builds chinook.db if missing
│   │   ├── db.py             # parameterised SQLite helpers
│   │   └── memory_db.py      # memory.db: checkpointer + preferences table
│   └── utils/
│       └── config.py         # all settings, read from .env
│
└── frontend/
    ├── .env.example          # copy to .env.local
    ├── app/
    │   ├── layout.tsx        # <html>, fonts, theme script, viewport
    │   ├── page.tsx          # the home page: <Chat />
    │   └── globals.css       # Tailwind + light/dark theme colors
    ├── components/
    │   ├── chat/             # chat screen: messages, input, progress, panel…
    │   ├── ui/               # shadcn/ui building blocks
    │   └── theme-toggle.tsx
    └── lib/
        ├── api.ts            # every call to the backend
        ├── types.ts          # TypeScript mirrors of the API's models
        ├── session-storage.ts
        ├── use-backend-status.ts
        └── theme.ts
```

---

## 🔌 API

| Method | Path | What it does |
|---|---|---|
| `GET` | `/api/health` | `{"status": "ok"}` when the server is up |
| `POST` | `/api/chat` | `{message, thread_id}` → the full answer at once |
| `POST` | `/api/chat/stream` | Same input. Streams `plan`, `step`, `answer` or `error` events (SSE) |
| `GET` | `/api/session/{thread_id}` | Verification status, customer ID, preferences |
| `POST` | `/api/session/{thread_id}/reset` | Forget a conversation |
| `GET` | `/api/samples` | Sample questions for the UI |

A `thread_id` is any string. The frontend creates a random one per
conversation and keeps it in localStorage.

---

## ⚙️ Configuration

Every setting lives in `backend/utils/config.py`. Each one is read from
`backend/.env` and has a sensible default. For example:

```bash
LLM_MODEL=openai/gpt-oss-120b        # main Groq model
LLM_FALLBACK_MODEL=openai/gpt-oss-20b
LLM_TEMPERATURE=0
FRONTEND_ORIGIN=http://localhost:3000  # pages allowed to call the API (CORS), comma-separated
DB_PATH=/data/chinook.db             # store the database elsewhere
MEMORY_DB_PATH=/data/memory.db       # where conversations are saved
MEMORY_RETENTION_DAYS=7              # delete chats unused for 7 days (0 = keep)
MUSIC_MAX_ROWS=50                    # show more catalog results
SAMPLE_QUESTIONS=First question||Second question
```

The frontend has one setting, `NEXT_PUBLIC_API_URL` in `frontend/.env.local`
(default `http://localhost:8000`).

To use other ports: `BACKEND_PORT=8001 FRONTEND_PORT=3001 ./dev.sh`. The script
passes the right addresses to both sides.

---

## 🧠 How the agents work

- **Supervisor** (`agents/supervisor.py`) returns a structured
  `RoutingDecision` (`route` + `needs_invoice_data`).
- **Verifier** (`agents/verifier.py`) extracts identity fields into a Pydantic
  model, then maps them to a `CustomerId`:
  - an exact match for an ID
  - a case-insensitive match for an email
  - a digits-only suffix match for a phone number, so country codes and
    formatting don't matter
- **Music** and **invoice** agents are LangGraph ReAct agents
  (`create_react_agent`). They choose a tool, read the real database and write
  the answer. The invoice agent gets tools built by
  `make_invoice_tools(customer_id)`. Those tools have no customer-ID input,
  because the ID is fixed in code from the verified session.
- **Memory agent** (`agents/memory_agent.py`) extracts music preferences from
  each message.

## 🔀 How the LangGraph workflow works

```
START → ingest → supervisor → (conditional routing) → … → compose → END
```

- **ingest** updates memory and tries to verify the customer from the message.
- **supervisor** sets the route. If a billing question was parked and the user
  is now verified, it brings that question back.
- **Routing:**
  - `music` → music → compose
  - `invoice` → invoice_gate → `invoice` if verified, otherwise
    `verify_request`
  - `both` → music → invoice_gate → (`invoice` | `verify_request`)
  - `unclear` → clarify
- **compose** merges the partial answers into one reply.

`/api/chat/stream` runs the same graph with `stream_mode="updates"`. It sends
one event per finished node, which drives the progress bar.

## 💾 How memory is saved

Everything the assistant remembers lives in **`backend/memory.db`**, a SQLite
file created on first start. It is kept separate from `chinook.db`, which
holds the store's sample data.

| What | Where in memory.db | Kept until |
|---|---|---|
| Conversation state: messages, verification, parked questions | LangGraph's `SqliteSaver` tables (`checkpoints`, `writes`) | **New session**, or 7 days without use |
| Preferences of a verified customer | `memory` table, key `customer:<id>` | 7 days without changes (shared by all their sessions) |
| Preferences stated before verifying | `memory` table, key `session:<thread_id>` | Verifying (moved onto the customer) or **New session** |
| Recently explored artist/genre | `memory` table, namespace `explored` | **New session** |

So a backend restart forgets nothing. The browser's copy of the messages
(localStorage) and the backend's saved state stay in step.

Old data is deleted automatically: at startup and once a day, anything unused
for `MEMORY_RETENTION_DAYS` days (default 7) is removed, so a public demo
doesn't keep visitors' chats forever. Set it to `0` to keep everything.

- **To wipe all memory:** stop the backend and delete `memory.db` (and any
  `memory.db-wal` / `memory.db-shm` next to it).
- **It contains customer conversations:** it is in `.gitignore`, so never
  commit it.
- **For production:** use a server database such as Postgres. LangGraph has a
  matching `PostgresSaver`.

---

## 🛠 Troubleshooting

| Problem | Fix |
|---|---|
| `Address already in use` / `Port 8000 is already in use` | Another copy is running. Stop it, or use other ports (see Configuration) |
| `./dev.sh` says the frontend is already running | Stop the `npm run dev` in your other terminal first |
| Yellow "Can't reach the server" banner | Start the backend. The page reconnects automatically |
| Requests fail when opened via `192.168.x.x:3000` | Use `http://localhost:3000`, or set `FRONTEND_ORIGIN` to that address |
| Answers fail with `model_not_found` | Groq retired the model. Set `LLM_MODEL` to a current one from https://console.groq.com/docs/models |
| `npm` fails with `EACCES` | Fix the npm cache owner: `sudo chown -R $(id -u):$(id -g) ~/.npm` |
