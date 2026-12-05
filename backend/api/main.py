"""FastAPI backend for the music store assistant.

Run from the backend/ folder with the venv active:
    uvicorn api.main:app --reload
Then open http://localhost:8000/docs to try the endpoints.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from database.memory_db import delete_older_than
from database.setup_db import initialize_database
from graph.workflow import get_workflow
from utils.config import FRONTEND_ORIGINS, MEMORY_DB_PATH, MEMORY_RETENTION_DAYS, has_api_key

from .rate_limit import limiter, rate_limit_exceeded
from .routes import router

log = logging.getLogger("uvicorn.error")  # shows up alongside Uvicorn's own messages


CLEANUP_EVERY_SECONDS = 24 * 60 * 60   # once a day


def _clean_up_old_memory() -> None:
    """Delete conversations and preferences older than MEMORY_RETENTION_DAYS."""
    try:
        conversations, entries = delete_older_than(MEMORY_RETENTION_DAYS)
        log.info(
            "Memory clean-up: deleted %d conversation(s) and %d saved preference/explored "
            "entries unused for %d days",
            conversations, entries, MEMORY_RETENTION_DAYS,
        )
    except Exception:
        log.exception("Memory clean-up failed")   # try again tomorrow; don't stop the server


async def _clean_up_daily() -> None:
    """Runs in the background for as long as the server is up."""
    while True:
        # to_thread: the clean-up uses blocking SQLite calls, so run it on a
        # worker thread instead of holding up requests.
        await asyncio.to_thread(_clean_up_old_memory)
        await asyncio.sleep(CLEANUP_EVERY_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the server starts, before it accepts any requests.
    db_path = initialize_database()   # checks chinook.db; downloads it only if missing
    get_workflow()                    # builds the LangGraph workflow and caches it
    log.info("Database ready at %s", db_path)
    log.info("Agent workflow ready; memory saved in %s", MEMORY_DB_PATH)
    log.info("Accepting requests from: %s", ", ".join(FRONTEND_ORIGINS))
    if not has_api_key():
        log.warning("GROQ_API_KEY is not set: chat requests will fail until it is added to .env")

    # Delete old conversations now and then once a day, in the background.
    cleanup = None
    if MEMORY_RETENTION_DAYS > 0:
        cleanup = asyncio.create_task(_clean_up_daily())
    else:
        log.info("Memory clean-up is off (MEMORY_RETENTION_DAYS=0): conversations are kept forever")

    yield  # the server runs here, handling requests

    # Code after yield runs once when the server shuts down: stop the clean-up loop.
    if cleanup:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup


app = FastAPI(
    title="Music Store API",
    description="Multi-agent customer support for a digital music store.",
    version="0.1.0",
    lifespan=lifespan,
)

# Rate limiting (see api/rate_limit.py): slowapi finds the limiter on
# app.state, and our handler turns "limit reached" into a friendly 429.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded)

# Browsers block a page on one address (the Next.js frontend) from calling
# another (this API) unless the API allows it. This allows the addresses in
# FRONTEND_ORIGIN (.env), comma-separated; default http://localhost:3000.
app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    """Quick check that the server is running."""
    return {"status": "ok"}


# The chat, session and samples endpoints live in routes.py.
app.include_router(router)
