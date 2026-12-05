"""App settings, read from the environment with sensible defaults."""
from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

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

# Groq sometimes rejects a tool call ("failed_generation"). Retry with a small
# temperature bump, then fall back to a more reliable model.
LLM_FALLBACK_MODEL = _env("LLM_FALLBACK_MODEL", "openai/gpt-oss-20b")
LLM_MAX_RETRIES = _env_int("LLM_MAX_RETRIES", 2)
LLM_RETRY_TEMPERATURE = _env_float("LLM_RETRY_TEMPERATURE", 0.4)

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
    return ChatGroq(model=model, temperature=temperature, api_key=GROQ_API_KEY)

def get_llm(model: str | None = None, temperature: float | None = None):
    return _build_llm(
        model or LLM_MODEL,
        LLM_TEMPERATURE if temperature is None else temperature,
    )

def _is_toolcall_failure(exc: Exception) -> bool:
    s = str(exc).lower()
    return (
        "failed_generation" in s
        or "failed to call a function" in s
        or "tool_use_failed" in s
        or "tool call validation failed" in s
    )

def run_agent_with_retry(build_agent, messages):
    """Run a ReAct agent, retrying past Groq's flaky tool-call errors.

    build_agent(model, temperature) returns a compiled agent. Try the primary
    model, retry with a temperature bump, then fall back to LLM_FALLBACK_MODEL.
    Non-tool-call errors are raised right away.
    """
    last_exc: Exception | None = None
    for model, temperature in _retry_attempts():
        try:
            return build_agent(model, temperature).invoke({"messages": messages})
        except Exception as exc:
            last_exc = exc
            if not _is_toolcall_failure(exc):
                raise
    assert last_exc is not None
    raise last_exc

def _retry_attempts() -> list[tuple[str, float]]:
    attempts = [(LLM_MODEL, 0.0)]
    attempts += [(LLM_MODEL, LLM_RETRY_TEMPERATURE)] * max(0, LLM_MAX_RETRIES)
    if LLM_FALLBACK_MODEL and LLM_FALLBACK_MODEL != LLM_MODEL:
        attempts.append((LLM_FALLBACK_MODEL, 0.0))
    return attempts

def run_structured_with_retry(schema, messages):
    """Run a structured-output call, retrying past Groq's flaky tool calls.

    Treats both an exception and a None result as a failure, retries with a
    temperature bump, then falls back to LLM_FALLBACK_MODEL. Returns None only if
    every attempt fails, so callers can keep their own fallback handling.
    """
    last_exc: Exception | None = None
    for model, temperature in _retry_attempts():
        try:
            llm = get_llm(model=model, temperature=temperature).with_structured_output(schema)
            result = llm.invoke(messages)
            if result is not None:
                return result
        except Exception as exc:
            last_exc = exc
            if not _is_toolcall_failure(exc):
                raise
    if last_exc is not None:
        raise last_exc
    return None
