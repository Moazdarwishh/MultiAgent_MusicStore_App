"""FastAPI backend for the music store assistant.

Run from the backend/ folder with the venv active:
    uvicorn api.main:app --reload
Then open http://localhost:8000/docs to try the endpoints.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded

from database.setup_db import initialize_database
from graph.workflow import get_workflow
from utils.config import FRONTEND_ORIGIN, MEMORY_DB_PATH, has_api_key

from .rate_limit import limiter, rate_limit_exceeded
from .routes import router

log = logging.getLogger("uvicorn.error")  # shows up alongside Uvicorn's own messages


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once when the server starts, before it accepts any requests.
    db_path = initialize_database()   # checks chinook.db; downloads it only if missing
    get_workflow()                    # builds the LangGraph workflow and caches it
    log.info("Database ready at %s", db_path)
    log.info("Agent workflow ready; memory saved in %s", MEMORY_DB_PATH)
    if not has_api_key():
        log.warning("GROQ_API_KEY is not set: chat requests will fail until it is added to .env")

    yield  # the server runs here, handling requests

    # Code after yield runs once when the server shuts down (nothing to clean up yet).


app = FastAPI(
    title="Music Store API",
    description="Multi-agent customer support for a digital music store.",
    version="0.1.0",
    lifespan=lifespan,
)

# Browsers block a page on one port (the Next.js frontend, 3000) from calling
# another port (this API, 8000) unless the API allows it. This allows it.
# The address comes from FRONTEND_ORIGIN in .env (default http://localhost:3000).
# Rate limiting (see api/rate_limit.py): slowapi finds the limiter on
# app.state, and our handler turns "limit reached" into a friendly 429.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    """Quick check that the server is running."""
    return {"status": "ok"}


# The chat, session and samples endpoints live in routes.py.
app.include_router(router)
