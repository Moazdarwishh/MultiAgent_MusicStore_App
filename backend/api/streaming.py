"""Stream one chat turn as Server-Sent Events (SSE).

Instead of one reply at the end, the browser receives a series of small
messages while the agents work. Each is one line "data: {json}" followed by
a blank line. Every event has a "type":

  plan    the steps this turn will go through (sent at the start, and again
          once the supervisor has chosen a route and the full path is known)
  step    one step finished
  answer  the final reply, same fields as POST /api/chat
  error   something failed; "detail" is a short message safe to show users

The frontend fills its progress bar from these: done steps / planned steps.
"""
from __future__ import annotations

import json
import logging
from typing import Iterator

from langchain_core.messages import HumanMessage

from graph.workflow import (
    get_session_state,
    get_workflow,
    route_after_gate,
    route_after_music,
    route_after_supervisor,
)
from utils.config import LLMBusyError

from .schemas import ChatResponse

log = logging.getLogger("uvicorn.error")

# What the browser sees when a turn fails. The real error goes only to the
# server log (log.exception below): it can contain internal details (file
# paths, library names, parts of the Groq API reply) that visitors shouldn't see.
ANSWER_FAILED = (
    "Sorry, the assistant couldn't answer just now. It may be busy; "
    "please try again in a moment."
)

# When both Groq models are at their free-tier limits (see LLMBusyError).
DEMO_BUSY = (
    "The demo has reached its free AI usage limit for now. "
    "Please try again in a few minutes."
)

# Words the user sees for each step. invoice_gate is left out: it is only a
# branch point in the graph and does no work.
STEP_LABELS = {
    "ingest": "Checking identity and preferences",
    "supervisor": "Routing your question",
    "music": "Searching the music catalog",
    "invoice": "Looking up your invoices",
    "verify_request": "Asking you to verify",
    "clarify": "Writing a reply",
    "compose": "Putting the answer together",
}
HIDDEN_STEPS = {"invoice_gate"}


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _plan_event(steps: list[str]) -> dict:
    return {
        "type": "plan",
        "steps": [{"node": n, "label": STEP_LABELS.get(n, n)} for n in steps],
    }


def _path_after_supervisor(route: str, verified: bool) -> list[str]:
    """Walk the graph's own routing functions to list the steps still to come.

    Reusing the workflow's functions keeps this in sync if the graph changes.
    """
    state = {"route": route, "verification_status": verified}
    path: list[str] = []
    node = route_after_supervisor(state)
    while node != "compose":
        path.append(node)
        if node == "music":
            node = route_after_music(state)
        elif node == "invoice_gate":
            node = route_after_gate(state)
        else:  # invoice, verify_request and clarify all lead to compose
            node = "compose"
    path.append("compose")
    return [n for n in path if n not in HIDDEN_STEPS]


def to_chat_response(state: dict) -> ChatResponse:
    """Turn the workflow's internal state into the public reply shape."""
    verified = bool(state.get("verification_status"))
    return ChatResponse(
        answer=state.get("final_answer") or "Sorry, I had no answer.",
        route=state.get("route") or "unclear",
        tools_used=state.get("tools_used") or [],
        verified=verified,
        customer_id=state.get("customer_id") if verified else None,
        needs_verification=bool(state.get("needs_verification")),
    )


def stream_turn(message: str, thread_id: str) -> Iterator[str]:
    """Run one turn and yield SSE text as each step finishes."""
    config = {"configurable": {"thread_id": thread_id}}
    verified = bool((get_session_state(thread_id) or {}).get("verification_status"))

    # Until the supervisor picks a route we only know the first two steps.
    yield _sse(_plan_event(["ingest", "supervisor"]))

    try:
        for chunk in get_workflow().stream(
            {"messages": [HumanMessage(content=message)]},
            config=config,
            stream_mode="updates",   # one chunk per finished node: {node_name: changes}
        ):
            for node, update in chunk.items():
                update = update or {}
                if node == "ingest" and update.get("verification_status"):
                    verified = True   # the user verified with this message
                if node in HIDDEN_STEPS:
                    continue
                yield _sse({"type": "step", "node": node, "label": STEP_LABELS.get(node, node)})
                if node == "supervisor":
                    route = update.get("route") or "unclear"
                    full = ["ingest", "supervisor"] + _path_after_supervisor(route, verified)
                    yield _sse({**_plan_event(full), "route": route})
    except LLMBusyError:
        log.warning("All models rate limited for thread %s", thread_id)
        yield _sse({"type": "error", "detail": DEMO_BUSY})
        return
    except Exception:
        log.exception("Streaming chat failed for thread %s", thread_id)
        yield _sse({"type": "error", "detail": ANSWER_FAILED})
        return

    final_state = get_session_state(thread_id) or {}
    yield _sse({"type": "answer", **to_chat_response(final_state).model_dump()})
