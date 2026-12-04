"""Request and response shapes for the API.

Each class describes one piece of JSON. FastAPI uses them to:
  - reject bad requests automatically (missing fields, wrong types),
  - shape what we send back, so internal state never leaks out by accident,
  - build the docs page at /docs.
The frontend (step 11) will have matching TypeScript types.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Route = Literal["music", "invoice", "both", "unclear"]


# ---------- What the frontend sends ----------

class ChatRequest(BaseModel):
    """One user message, sent to POST /api/chat."""

    message: str = Field(
        min_length=1,
        max_length=2000,
        description="What the user typed.",
        examples=["What albums do you have by AC/DC?"],
    )
    thread_id: str = Field(
        min_length=1,
        max_length=100,
        description="Identifies the conversation. The frontend makes one per chat and reuses it.",
        examples=["3f6c2a9e-1b7d-4e5a-9c11-0d2f8a7b6e44"],
    )


# ---------- What the backend sends back ----------

class Preferences(BaseModel):
    """Music the user said they like, plus what they browsed this session."""

    favorite_genre: Optional[str] = None
    favorite_artist: Optional[str] = None
    liked_songs: list[str] = Field(default_factory=list)
    recent_artist: Optional[str] = Field(default=None, description="Artist explored this session.")
    recent_genre: Optional[str] = Field(default=None, description="Genre explored this session.")


class ChatResponse(BaseModel):
    """The assistant's reply to one message."""

    answer: str = Field(description="The reply, in Markdown.")
    route: Route = Field(description="Which specialist(s) handled it.")
    tools_used: list[str] = Field(default_factory=list, description="Database tools the agents called.")
    verified: bool = Field(description="Whether the customer is verified after this message.")
    customer_id: Optional[int] = Field(default=None, description="Set once verified.")
    needs_verification: bool = Field(
        default=False,
        description="True when the reply is asking the user to verify before invoice data is shown.",
    )


class SessionInfo(BaseModel):
    """Everything the sidebar shows, from GET /api/session/{thread_id}."""

    thread_id: str
    # False when the server has no saved history for this conversation (for
    # example memory.db was deleted). The browser may still show old messages
    # then, and uses this to warn that the assistant no longer remembers them.
    known: bool
    verified: bool
    customer_id: Optional[int] = None
    preferences: Preferences


class SamplesResponse(BaseModel):
    """Example questions for the sample buttons."""

    questions: list[str]


class ResetResponse(BaseModel):
    """Confirms a conversation was cleared. The frontend then starts a new thread_id."""

    thread_id: str
    reset: bool = True
