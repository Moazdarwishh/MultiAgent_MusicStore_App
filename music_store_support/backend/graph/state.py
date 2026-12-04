"""Shared state for the support graph. `messages` accumulates via add_messages;
the rest is overwritten each turn and persisted by the checkpointer per thread."""
from __future__ import annotations

from typing import Annotated, List, Optional

from typing_extensions import TypedDict

from langgraph.graph.message import add_messages

class SupportState(TypedDict, total=False):
    messages: Annotated[list, add_messages]

    customer_id: Optional[int]
    verification_status: bool
    verification_failed: bool  # identifier given but matched no customer
    just_verified: bool        # verified on this turn
    verification_debug: str    # for the debug panel

    loaded_memory: str
    memory_key: str
    session_id: str

    route: str                       # music | invoice | both | unclear
    needs_verification: bool
    pending_sensitive_question: str  # invoice question parked until verified
    pending_music_question: str      # music part parked alongside (for 'both')

    music_question: str
    invoice_question: str

    music_answer: str
    invoice_answer: str
    clarify_answer: str
    final_answer: str

    tools_used: List[str]
