"""The LangGraph workflow.

One turn: START -> ingest -> supervisor -> (routing) -> compose -> END.
If an invoice question arrives unverified, it's parked in state and the
SQLite checkpointer (memory.db) keeps it until the user verifies on a later
turn, even if the server restarts in between.
"""
from __future__ import annotations

from functools import lru_cache

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, StateGraph

from agents.invoice_agent import run_invoice_agent
from database.db import run_query
from database.memory_db import get_checkpointer
from agents.memory_agent import (
    customer_key,
    migrate_session_to_customer,
    record_request,
    render_memory,
    session_key,
    update_memory_from_text,
)
from agents.music_agent import run_music_agent
from agents.supervisor import classify_route
from agents.verifier import verify_customer
from graph.state import SupportState
from utils.config import LLMBusyError, invoke_llm

@lru_cache(maxsize=1)
def _customer_id_range() -> tuple[int, int]:
    """Lowest and highest customer ID in the database (1 and 59 in Chinook).
    Read once, so the hint below stays right if the sample data changes."""
    row = run_query("SELECT MIN(CustomerId) AS lo, MAX(CustomerId) AS hi FROM Customer")[0]
    return row["lo"], row["hi"]


def _verification_failed_message() -> str:
    """Shown whenever the user gave an ID, email or phone that matches nobody.

    It doesn't say which detail was wrong: "that email isn't a customer" would
    let anyone test which emails belong to customers (account enumeration).
    """
    lo, hi = _customer_id_range()
    return (
        "I couldn't find an account matching those details. Please check your "
        "**Customer ID**, the **email** on your account, or your **phone number** "
        f"and try again. In this demo, customer IDs run from {lo} to {hi}."
    )


def _last_user_text(state: SupportState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return msg.content
        if isinstance(msg, dict) and msg.get("role") == "user":
            return msg.get("content", "")
    return ""

def ingest_node(state: SupportState, config) -> dict:
    # Try to verify the customer from the message, then update memory.
    thread_id = config["configurable"]["thread_id"]
    text = _last_user_text(state)

    out: dict = {
        "tools_used": [],
        "music_answer": "",
        "invoice_answer": "",
        "clarify_answer": "",
        "needs_verification": False,
        "verification_failed": False,
        "just_verified": False,
    }

    customer_id = state.get("customer_id")
    if not state.get("verification_status"):
        resolved_id, ident = verify_customer(text)
        extracted = ", ".join(
            part
            for part in [
                f"id={ident.customer_id}" if ident.customer_id is not None else "",
                f"email={ident.email}" if ident.email else "",
                f"phone={ident.phone}" if ident.phone else "",
            ]
            if part
        ) or "nothing"
        if resolved_id is not None:
            customer_id = resolved_id
            out["customer_id"] = resolved_id
            out["verification_status"] = True
            out["just_verified"] = True
            out["verification_debug"] = f"extracted [{extracted}] -> matched customer #{resolved_id}"
            migrate_session_to_customer(thread_id, resolved_id)
        elif ident.customer_id is not None or ident.email or ident.phone:
            out["verification_failed"] = True
            out["verification_debug"] = f"extracted [{extracted}] -> no matching customer"
        else:
            out["verification_debug"] = "no identifier found in message"

    key = customer_key(customer_id) if customer_id else session_key(thread_id)
    update_memory_from_text(key, text)
    out["memory_key"] = key
    out["session_id"] = thread_id
    out["loaded_memory"] = render_memory(key, thread_id)

    return out

def supervisor_node(state: SupportState) -> dict:
    text = _last_user_text(state)
    decision = classify_route(text)
    route = decision.route

    music_q = decision.music_question or text
    invoice_q = decision.invoice_question or text

    pending_inv = state.get("pending_sensitive_question") or ""
    pending_mus = state.get("pending_music_question") or ""
    verified = bool(state.get("verification_status"))

    out = {"route": route, "music_question": music_q, "invoice_question": invoice_q}

    # If a parked invoice question exists and the user just verified, pick it back up.
    if pending_inv and verified:
        invoice_q = pending_inv
        if pending_mus:
            music_q = pending_mus
            route = "both"
        elif route in ("unclear", "invoice"):
            route = "invoice"
        elif route == "music":
            route = "both"
        out = {
            "route": route,
            "music_question": music_q,
            "invoice_question": invoice_q,
            "pending_sensitive_question": "",
            "pending_music_question": "",
        }

    return out

def music_node(state: SupportState) -> dict:
    answer, tools, requested = run_music_agent(
        state.get("music_question", ""), state.get("loaded_memory", "")
    )
    sid = state.get("session_id")
    if (
        state.get("verification_status")
        and sid
        and (requested.get("artist") or requested.get("genre"))
    ):
        record_request(sid, artist=requested.get("artist"), genre=requested.get("genre"))
    return {
        "music_answer": answer,
        "tools_used": (state.get("tools_used") or []) + tools,
    }

def invoice_gate_node(state: SupportState) -> dict:
    # The conditional edge does the work; this is just a branch point.
    return {}

def invoice_node(state: SupportState) -> dict:
    # Second safety net: the gate should never send an unverified user here,
    # but if it ever did, refuse instead of reading any invoices.
    customer_id = state.get("customer_id")
    if not state.get("verification_status") or customer_id is None:
        return {
            "invoice_answer": "I need to verify your identity before I can look up purchases.",
            "pending_sensitive_question": "",
        }
    answer, tools = run_invoice_agent(state.get("invoice_question", ""), customer_id)
    return {
        "invoice_answer": answer,
        "tools_used": (state.get("tools_used") or []) + tools,
        "pending_sensitive_question": "",
    }

def verify_request_node(state: SupportState) -> dict:
    # Ask for ID and park the question(s) for the next turn. For a 'both' request
    # we park the music part too, so the user gets both answers once verified.
    parked = state.get("invoice_question") or _last_user_text(state)
    parked_music = state.get("music_question", "") if state.get("route") == "both" else ""
    if state.get("verification_failed"):
        message = _verification_failed_message()
    else:
        message = (
            "To pull up your purchase and invoice information I first need to "
            "verify your identity. Could you please provide one of the following: "
            "your **Customer ID**, the **email** on your account, or your "
            "**phone number**?"
        )
    return {
        "needs_verification": True,
        "pending_sensitive_question": parked,
        "pending_music_question": parked_music,
        "invoice_answer": message,
    }

_GENERAL_SYSTEM = (
    "You are a friendly customer-support assistant for a digital music store. "
    "The user's latest message is small talk or otherwise not a direct "
    "catalog/invoice query. Respond naturally and helpfully:\n"
    "- If they greet you, greet back warmly and briefly say what you can do "
    "(answer catalog questions and, after verification, purchase questions).\n"
    "- If they ask what their saved preferences are, answer using the "
    "'Saved preferences' provided below. If none are saved, tell them so.\n"
    "- If they're confused, give a concrete example question they could ask.\n"
    "CRITICAL: You have NO access to the catalog database or purchase records in "
    "this reply. NEVER name, list, or invent any specific albums, songs, artists, "
    "genres, prices, dates, or purchase details. If they ask about catalog items, "
    "tell them to ask directly (e.g. 'What albums do you have by X?'); if they ask "
    "about purchases, ask them to verify with a Customer ID, email, or phone. Only "
    "mention preferences explicitly listed in 'Saved preferences' below. "
    "Keep it concise and warm."
)

def clarify_node(state: SupportState) -> dict:
    if state.get("just_verified"):
        cid = state.get("customer_id")
        message = (
            f"✅ You're verified, customer #{cid}! You can now ask me about your "
            "purchases — for example your most recent purchase, an invoice total, "
            "your highest-priced tracks, or who your support representative is. "
            "I can also help with our music catalog anytime."
        )
        return {"clarify_answer": message}

    # They tried to verify (e.g. "my id is 60") but nobody matched. Say so
    # plainly instead of asking the LLM, which doesn't know the lookup failed
    # and used to reply "Thanks for sharing your Customer ID".
    if state.get("verification_failed"):
        return {"clarify_answer": _verification_failed_message()}

    text = _last_user_text(state)
    memory = state.get("loaded_memory") or "(none saved yet)"
    try:
        reply = invoke_llm(
            [
                ("system", _GENERAL_SYSTEM),
                ("human", f"Saved preferences: {memory}\n\nUser message: {text}"),
            ]
        )
        message = reply.content
    except LLMBusyError:
        raise  # every model is rate limited: the visitor sees "the demo is busy"
    except Exception:
        message = (
            "I'm here to help with our music catalog (artists, albums, songs, "
            "genres, recommendations) and with your purchase/invoice information. "
            "What would you like to know?"
        )
    return {"clarify_answer": message}

def compose_node(state: SupportState) -> dict:
    # Stitch the music / invoice / clarify parts into one reply.
    segments: list[tuple[str | None, str]] = []

    if state.get("music_answer"):
        segments.append(("🎵 Music Catalog", state["music_answer"]))

    if state.get("invoice_answer"):
        title = "🔒 Verification Needed" if state.get("needs_verification") else "🧾 Invoice & Billing"
        segments.append((title, state["invoice_answer"]))

    if state.get("clarify_answer"):
        segments.append((None, state["clarify_answer"]))

    # A failed verification must never go unmentioned. The verify-request and
    # clarify steps already explain it; on the music route ("my id is 60, any
    # AC/DC albums?") nothing else would, so put the notice first.
    if (
        state.get("verification_failed")
        and not state.get("needs_verification")
        and not state.get("clarify_answer")
    ):
        segments.insert(0, ("🔒 Verification", _verification_failed_message()))

    if not segments:
        final = (
            "I'm sorry, I wasn't able to put together an answer for that. "
            "Could you rephrase your question?"
        )
    elif len(segments) == 1 and segments[0][0] is None:
        final = segments[0][1]
    elif len(segments) == 1:
        final = segments[0][1]
    else:
        blocks = []
        for title, body in segments:
            blocks.append(f"**{title}**\n{body}" if title else body)
        final = "\n\n".join(blocks)

    return {"final_answer": final, "messages": [AIMessage(content=final)]}

def route_after_supervisor(state: SupportState) -> str:
    route = state.get("route", "unclear")
    if route == "music":
        return "music"
    if route == "unclear":
        return "clarify"
    if route == "both":
        return "music" if state.get("verification_status") else "invoice_gate"
    return "invoice_gate"       # route == "invoice"

def route_after_music(state: SupportState) -> str:
    return "invoice_gate" if state.get("route") == "both" else "compose"

def route_after_gate(state: SupportState) -> str:
    return "invoice" if state.get("verification_status") else "verify_request"

def build_graph():
    graph = StateGraph(SupportState)

    graph.add_node("ingest", ingest_node)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("music", music_node)
    graph.add_node("invoice_gate", invoice_gate_node)
    graph.add_node("invoice", invoice_node)
    graph.add_node("verify_request", verify_request_node)
    graph.add_node("clarify", clarify_node)
    graph.add_node("compose", compose_node)

    graph.add_edge(START, "ingest")
    graph.add_edge("ingest", "supervisor")

    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {"music": "music", "invoice_gate": "invoice_gate", "clarify": "clarify"},
    )
    graph.add_conditional_edges(
        "music",
        route_after_music,
        {"invoice_gate": "invoice_gate", "compose": "compose"},
    )
    graph.add_conditional_edges(
        "invoice_gate",
        route_after_gate,
        {"invoice": "invoice", "verify_request": "verify_request"},
    )
    graph.add_edge("invoice", "compose")
    graph.add_edge("verify_request", "compose")
    graph.add_edge("clarify", "compose")
    graph.add_edge("compose", END)

    # The checkpointer saves the state after every step, per thread_id, in memory.db.
    return graph.compile(checkpointer=get_checkpointer())

@lru_cache(maxsize=1)
def get_workflow():
    return build_graph()

def run_turn(user_text: str, thread_id: str) -> dict:
    workflow = get_workflow()
    config = {"configurable": {"thread_id": thread_id}}
    return workflow.invoke(
        {"messages": [HumanMessage(content=user_text)]}, config=config
    )

def get_session_state(thread_id: str) -> dict:
    workflow = get_workflow()
    config = {"configurable": {"thread_id": thread_id}}
    snapshot = workflow.get_state(config)
    return snapshot.values if snapshot else {}
