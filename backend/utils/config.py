"""App settings, read from the environment with sensible defaults."""
from __future__ import annotations

import logging
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger("uvicorn.error")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default

def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except (TypeError, ValueError):
        return default

def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except (TypeError, ValueError):
        return default

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
LLM_MODEL = _env("LLM_MODEL", "openai/gpt-oss-120b")
LLM_TEMPERATURE = _env_float("LLM_TEMPERATURE", 0.7)

# The fallback model is used when the main one fails:
# - Groq sometimes rejects a tool call ("failed_generation"): retry the main
#   model with a small temperature bump, then try the fallback model.
# - The main model hit Groq's rate limit (each model has its own limits) or
#   Groq is unreachable: switch to the fallback model straight away.
LLM_FALLBACK_MODEL = _env("LLM_FALLBACK_MODEL", "openai/gpt-oss-20b")
LLM_MAX_RETRIES = _env_int("LLM_MAX_RETRIES", 2)
LLM_RETRY_TEMPERATURE = _env_float("LLM_RETRY_TEMPERATURE", 0.4)
# How often Groq's own client retries a failed request before giving up.
# On a rate limit it waits (up to 60 seconds) before each retry, so it is off
# by default: switching to the fallback model answers the visitor sooner.
LLM_HTTP_RETRIES = _env_int("LLM_HTTP_RETRIES", 0)

DB_FILENAME = "chinook.db"
DB_PATH = _env("DB_PATH", os.path.join(BASE_DIR, DB_FILENAME))
# Where conversations and preferences are saved, so a restart keeps them.
MEMORY_DB_PATH = _env("MEMORY_DB_PATH", os.path.join(BASE_DIR, "memory.db"))
# Conversations and saved preferences unused for this many days are deleted
# (checked at startup and once a day). 0 keeps everything forever.
MEMORY_RETENTION_DAYS = _env_int("MEMORY_RETENTION_DAYS", 7)
CHINOOK_SQL_URL = _env(
    "CHINOOK_SQL_URL",
    "https://raw.githubusercontent.com/lerocha/chinook-database/master/"
    "ChinookDatabase/DataSources/Chinook_Sqlite.sql",
)
DB_DOWNLOAD_TIMEOUT = _env_int("DB_DOWNLOAD_TIMEOUT", 120)

MUSIC_MAX_ROWS = _env_int("MUSIC_MAX_ROWS", 30)
GENRE_SAMPLE_SIZE = _env_int("GENRE_SAMPLE_SIZE", 15)
SONG_SEARCH_LIMIT = _env_int("SONG_SEARCH_LIMIT", 20)
INVOICE_LIST_LIMIT = _env_int("INVOICE_LIST_LIMIT", 15)
INVOICE_PRICE_LIMIT = _env_int("INVOICE_PRICE_LIMIT", 20)

PHONE_MIN_DIGITS = _env_int("PHONE_MIN_DIGITS", 6)
PHONE_SUFFIX_MATCH = _env_int("PHONE_SUFFIX_MATCH", 8)

# The web pages allowed to call this API (CORS): one address, or several
# separated by commas, e.g. "https://my-app.vercel.app,http://localhost:3000".
# Spaces and a trailing "/" are removed: browsers send the origin without a
# slash, so "https://my-app.vercel.app/" would never match.
def _origins(value: str) -> list[str]:
    return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]

FRONTEND_ORIGINS = _origins(_env("FRONTEND_ORIGIN", "http://localhost:3000"))

# Rate limits for the chat endpoints (see api/rate_limit.py). Each message
# makes several Groq calls, so these protect your Groq quota on a public demo.
# A visitor is recognised by their IP address. Set any of them to 0 to turn it off.
RATE_LIMIT_PER_MINUTE = _env_int("RATE_LIMIT_PER_MINUTE", 10)        # per visitor
RATE_LIMIT_PER_DAY = _env_int("RATE_LIMIT_PER_DAY", 100)             # per visitor
RATE_LIMIT_TOTAL_PER_DAY = _env_int("RATE_LIMIT_TOTAL_PER_DAY", 1000) # all visitors together

_DEFAULT_SAMPLES = [
    "My phone number is +55 (12) 3923-5555. How much was my most recent "
    "purchase? What albums do you have by the Rolling Stones?",
    "List some songs that match my preferences",
    "How much was my most recent purchase? What albums do you have by the "
    "Rolling Stones?",
    "What songs do you have in the Jazz genre?",
    "Do you have any albums by Metallica?",
    "Who is the support representative for my account?",
]
_samples_env = os.getenv("SAMPLE_QUESTIONS")
SAMPLE_QUESTIONS = (
    [q.strip() for q in _samples_env.split("||") if q.strip()]
    if _samples_env
    else _DEFAULT_SAMPLES
)

def has_api_key() -> bool:
    return bool(GROQ_API_KEY)

@lru_cache(maxsize=4)
def _build_llm(model: str, temperature: float):
    from langchain_groq import ChatGroq

    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set. Add it to your .env file.")
    return ChatGroq(
        model=model,
        temperature=temperature,
        api_key=GROQ_API_KEY,
        max_retries=LLM_HTTP_RETRIES,
    )

def get_llm(model: str | None = None, temperature: float | None = None):
    return _build_llm(
        model or LLM_MODEL,
        LLM_TEMPERATURE if temperature is None else temperature,
    )

class LLMBusyError(RuntimeError):
    """Every model we tried is at its Groq rate limit. The API turns this into
    a "demo is busy" message instead of the general error."""


def _is_toolcall_failure(exc: Exception) -> bool:
    s = str(exc).lower()
    return (
        "failed_generation" in s
        or "failed to call a function" in s
        or "tool_use_failed" in s
        or "tool call validation failed" in s
    )

def _is_rate_limit(exc: Exception) -> bool:
    """Groq answered 429: too many requests or tokens for this model."""
    from groq import RateLimitError

    s = str(exc).lower()
    return isinstance(exc, RateLimitError) or "rate_limit_exceeded" in s or "error code: 429" in s

def _is_unavailable(exc: Exception) -> bool:
    """Groq couldn't be reached, timed out, or had a server error (5xx)."""
    from groq import APIConnectionError, InternalServerError

    return isinstance(exc, (APIConnectionError, InternalServerError))

def _retry_attempts() -> list[tuple[str, float | None]]:
    attempts: list[tuple[str, float | None]] = [(LLM_MODEL, 0.0)]
    attempts += [(LLM_MODEL, LLM_RETRY_TEMPERATURE)] * max(0, LLM_MAX_RETRIES)
    if LLM_FALLBACK_MODEL and LLM_FALLBACK_MODEL != LLM_MODEL:
        attempts.append((LLM_FALLBACK_MODEL, 0.0))
    return attempts

def _with_fallback(call, attempts: list[tuple[str, float | None]]):
    """Run call(model, temperature) through the attempts until one succeeds.

    - A result of None counts as a failure: try the next attempt.
    - A failed tool call: try the next attempt (same model, then fallback).
    - A rate limit or an unreachable Groq: skip the rest of this model's
      attempts and go straight to the next model.
    - Any other error is raised right away.
    If the last error was a rate limit, raises LLMBusyError.
    """
    last_exc: Exception | None = None
    i = 0
    while i < len(attempts):
        model, temperature = attempts[i]
        i += 1
        try:
            result = call(model, temperature)
            if result is not None:
                return result
        except Exception as exc:
            last_exc = exc
            if _is_rate_limit(exc) or _is_unavailable(exc):
                reason = "Rate limited" if _is_rate_limit(exc) else "Groq unavailable"
                while i < len(attempts) and attempts[i][0] == model:
                    i += 1
                if i < len(attempts):
                    log.warning("%s on %s, switching to %s", reason, model, attempts[i][0])
                else:
                    log.warning("%s on %s, no model left to try", reason, model)
            elif not _is_toolcall_failure(exc):
                raise
    if last_exc is not None:
        if _is_rate_limit(last_exc):
            raise LLMBusyError("All models are at their Groq rate limit") from last_exc
        raise last_exc
    return None

def run_agent_with_retry(build_agent, messages):
    """Run a ReAct agent. build_agent(model, temperature) returns a compiled
    agent. See _with_fallback for how failures are retried."""
    return _with_fallback(
        lambda model, temperature: build_agent(model, temperature).invoke({"messages": messages}),
        _retry_attempts(),
    )

def run_structured_with_retry(schema, messages):
    """Run a structured-output call. Returns None only if every attempt gave
    no result, so callers can keep their own fallback handling."""
    return _with_fallback(
        lambda model, temperature: get_llm(model=model, temperature=temperature)
        .with_structured_output(schema)
        .invoke(messages),
        _retry_attempts(),
    )

def invoke_llm(messages):
    """A plain LLM call (no tools) that switches to the fallback model on a
    rate limit. Uses the usual temperature (LLM_TEMPERATURE)."""
    attempts: list[tuple[str, float | None]] = [(LLM_MODEL, None)]
    if LLM_FALLBACK_MODEL and LLM_FALLBACK_MODEL != LLM_MODEL:
        attempts.append((LLM_FALLBACK_MODEL, None))
    return _with_fallback(
        lambda model, temperature: get_llm(model=model, temperature=temperature).invoke(messages),
        attempts,
    )
