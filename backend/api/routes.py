"""The API endpoints. Each one is a thin layer over the agents and the
LangGraph workflow, which do the real work.

The functions are plain `def`, not `async def`, on purpose: the workflow makes
slow, blocking LLM calls, and FastAPI runs plain `def` endpoints in a thread
pool so one user's request doesn't freeze the server for everyone else.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from agents.memory_agent import (
    clear_explored,
    customer_key,
    get_explored,
    peek_memory,
    reset_memory,
    session_key,
)
from graph.workflow import get_session_state, get_workflow, run_turn
from utils.config import SAMPLE_QUESTIONS, LLMBusyError

from .rate_limit import chat_rate_limit
from .schemas import (
    ChatRequest,
    ChatResponse,
    Preferences,
    ResetResponse,
    SamplesResponse,
    SessionInfo,
)
from .streaming import ANSWER_FAILED, DEMO_BUSY, stream_turn, to_chat_response

log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/api")


@router.post("/chat", response_model=ChatResponse)
@chat_rate_limit
def chat(request: Request, req: ChatRequest) -> ChatResponse:
    """Send one message and get the assistant's reply."""
    try:
        result = run_turn(req.message, req.thread_id)
    except LLMBusyError:
        log.warning("All models rate limited for thread %s", req.thread_id)
        raise HTTPException(status_code=503, detail=DEMO_BUSY)
    except Exception:
        # Log the full error for you; send the browser a short, generic one.
        log.exception("Chat failed for thread %s", req.thread_id)
        raise HTTPException(status_code=502, detail=ANSWER_FAILED)

    return to_chat_response(result)


@router.post("/chat/stream")
@chat_rate_limit
def chat_stream(request: Request, req: ChatRequest) -> StreamingResponse:
    """Like /chat, but streams progress events while the agents work.

    Returns Server-Sent Events: plan, step, then answer (or error).
    See api/streaming.py for the event shapes.
    """
    return StreamingResponse(
        stream_turn(req.message, req.thread_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",   # don't let anything store the stream
            "X-Accel-Buffering": "no",     # don't let proxies hold events back
        },
    )


@router.get("/session/{thread_id}", response_model=SessionInfo)
def get_session(thread_id: str) -> SessionInfo:
    """Verification status and saved preferences for one conversation."""
    state = get_session_state(thread_id) or {}
    verified = bool(state.get("verification_status"))
    customer_id = state.get("customer_id") if verified else None

    # A verified customer's preferences are
    # stored under their customer ID, otherwise under this conversation.
    key = customer_key(customer_id) if customer_id else session_key(thread_id)
    mem = peek_memory(key)
    explored = get_explored(thread_id)

    return SessionInfo(
        thread_id=thread_id,
        known=bool(state.get("messages")),  # any saved messages = we remember it
        verified=verified,
        customer_id=customer_id,
        preferences=Preferences(
            favorite_genre=mem.get("favorite_genre"),
            favorite_artist=mem.get("favorite_artist"),
            liked_songs=list(mem.get("liked_songs") or []),
            recent_artist=explored.get("artist"),
            recent_genre=explored.get("genre"),
        ),
    )


@router.post("/session/{thread_id}/reset", response_model=ResetResponse)
def reset_session(thread_id: str) -> ResetResponse:
    """Forget one conversation (the "New session" button).

    Clears the conversation history, any parked invoice question, and the
    preferences stated before verifying. A verified customer's saved
    preferences are kept.
    """
    reset_memory(session_key(thread_id))
    clear_explored(thread_id)
    get_workflow().checkpointer.delete_thread(thread_id)
    return ResetResponse(thread_id=thread_id)


@router.get("/samples", response_model=SamplesResponse)
def samples() -> SamplesResponse:
    """Example questions for the sample buttons."""
    return SamplesResponse(questions=SAMPLE_QUESTIONS)
