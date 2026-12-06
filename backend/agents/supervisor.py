"""Supervisor: routes a message and splits it into per-agent sub-questions."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from utils.config import LLMBusyError, run_structured_with_retry

Route = Literal["music", "invoice", "both", "unclear"]

class RoutingDecision(BaseModel):
    route: Route = Field(
        description=(
            "Where to send the request: 'music' for catalog questions "
            "(artists, albums, tracks, genres, recommendations); 'invoice' for "
            "billing/purchase questions (totals, dates, recent purchase, support "
            "rep); 'both' when the message contains BOTH kinds of question; "
            "'unclear' when there is no actionable music or invoice question."
        )
    )
    needs_invoice_data: bool = Field(
        description="True if answering requires the customer's private invoice/billing data."
    )
    music_question: Optional[str] = Field(
        default=None,
        description=(
            "ONLY the music-catalog part of the user's message, rewritten as a "
            "standalone question (e.g. 'What albums do you have by the Rolling "
            "Stones?'). Null if the message has no music part."
        ),
    )
    invoice_question: Optional[str] = Field(
        default=None,
        description=(
            "ONLY the billing/invoice part of the user's message, rewritten as a "
            "standalone question (e.g. 'How much was my most recent purchase?'). "
            "Null if the message has no invoice/billing part."
        ),
    )
    reasoning: str = Field(description="One short sentence explaining the choice.")

_SUPERVISOR_SYSTEM = (
    "You are the supervisor of a music-store support system. Read the user's "
    "message and do two things.\n"
    "1) Classify the route. Music-catalog questions are about artists, albums, "
    "tracks, genres, song availability or recommendations. Invoice questions are "
    "about a customer's purchases, totals, dates, most recent purchase, "
    "highest-priced items, or their support representative. A message can contain "
    "both. If the user only provides identity details (phone, email or ID) with no "
    "actual question and there is no prior pending question, treat it as 'unclear'.\n"
    "2) Split the message into sub-questions: put ONLY the music part in "
    "music_question and ONLY the billing/invoice part in invoice_question, each "
    "rewritten as a clear standalone question. If a part is absent, leave that "
    "field null. Never mix billing content into music_question or vice versa.\n"
    "Example: 'My phone is +55... How much was my most recent purchase? What "
    "albums do you have by the Rolling Stones?' -> route='both', "
    "invoice_question='How much was my most recent purchase?', "
    "music_question='What albums do you have by the Rolling Stones?'."
)

def classify_route(question: str) -> RoutingDecision:
    try:
        result = run_structured_with_retry(
            RoutingDecision, [("system", _SUPERVISOR_SYSTEM), ("human", question)]
        )
        if result is not None:
            return result
    except LLMBusyError:
        # Every model is at its rate limit: stop here so the visitor sees
        # "the demo is busy" instead of a made-up fallback answer.
        raise
    except Exception:
        pass
    return RoutingDecision(
        route="unclear", needs_invoice_data=False, reasoning="Fallback."
    )
