"""Rate limiting for the chat endpoints, using slowapi.

A rate limiter counts requests and refuses extra ones with HTTP 429
("Too Many Requests"). Only chatting is limited: every message makes several
Groq calls, while the other endpoints are cheap.

Three limits, all shared by /api/chat and /api/chat/stream:
  - per visitor, per minute  stops someone (or a script) firing messages fast
  - per visitor, per day     stops one person using the whole day's quota
  - everyone, per day        a ceiling even if a bot uses many IP addresses

The counts are kept in memory: they reset when the server restarts, and each
server copy counts on its own. That's fine for one small demo server.
"""
from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from utils.config import (
    RATE_LIMIT_PER_DAY,
    RATE_LIMIT_PER_MINUTE,
    RATE_LIMIT_TOTAL_PER_DAY,
)

# get_remote_address reads the visitor's IP address from the request.
limiter = Limiter(key_func=get_remote_address)

_SCOPE = "chat"  # one shared count for both chat endpoints


def _everyone() -> str:
    """Key for the overall limit: the same for every visitor, so they all add up."""
    return "everyone"


# (limit, who it counts, message shown in the chat when it's reached)
_LIMITS = [
    (
        RATE_LIMIT_PER_MINUTE, "minute", get_remote_address,
        "You're sending messages quickly. Please wait a minute and try again.",
    ),
    (
        RATE_LIMIT_PER_DAY, "day", get_remote_address,
        f"You've reached today's limit of {RATE_LIMIT_PER_DAY} messages for this demo. "
        "Please come back tomorrow.",
    ),
    (
        RATE_LIMIT_TOTAL_PER_DAY, "day", _everyone,
        "This demo has reached its message limit for today. Please come back tomorrow.",
    ),
]


def chat_rate_limit(func):
    """Decorator for a chat endpoint: applies every limit that isn't 0.

    The endpoint must take a `request: Request` argument: slowapi reads the
    visitor's address from it.
    """
    for count, period, key_func, message in _LIMITS:
        if count > 0:
            func = limiter.shared_limit(
                f"{count}/{period}",
                scope=f"{_SCOPE}-{period}-{key_func.__name__}",
                key_func=key_func,
                error_message=message,
            )(func)
    return func


def rate_limit_exceeded(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Answer 429 in FastAPI's usual {"detail": "..."} shape, which the
    frontend already shows as a chat message."""
    return JSONResponse(status_code=429, content={"detail": exc.detail})
