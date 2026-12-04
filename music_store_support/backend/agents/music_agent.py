"""Music Catalog sub-agent: a ReAct agent over the music tools."""
from __future__ import annotations

from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from tools.music_tools import MUSIC_TOOLS
from utils.config import get_llm, run_agent_with_retry

_MUSIC_SYSTEM = (
    "You are the Music Catalog specialist for a digital music store. "
    "Answer questions about artists, albums, tracks, genres, song availability "
    "and recommendations. Always use the provided tools to read the real "
    "catalog database; never invent songs, albums or artists. "
    "If a tool returns no results, say so honestly and suggest alternatives. "
    "Be warm, concise and well-formatted. Only answer the music part of the "
    "user's request; ignore any billing/invoice parts.\n"
    "For a 'songs that match my preferences' request: recommend tracks by the "
    "user's favorite artist or genre if they have one; otherwise use the artist "
    "or genre they recently explored (shown below)."
)

@lru_cache(maxsize=8)
def _get_music_agent(model: str, temperature: float):
    return create_react_agent(
        get_llm(model=model, temperature=temperature), MUSIC_TOOLS
    )

def _extract_requested(messages) -> dict:
    # Grab the artist/genre the agent searched for, to remember as a soft preference.
    requested = {"artist": None, "genre": None}
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or []:
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
            args = call.get("args") if isinstance(call, dict) else getattr(call, "args", None)
            if not name or not isinstance(args, dict):
                continue
            if name in ("get_albums_by_artist", "get_tracks_by_artist") and args.get("artist"):
                requested["artist"] = args["artist"]
            elif name == "get_songs_by_genre" and args.get("genre"):
                requested["genre"] = args["genre"]
    return requested

def run_music_agent(question: str, memory_context: str = "") -> tuple[str, list[str], dict]:
    system_text = _MUSIC_SYSTEM
    if memory_context:
        system_text += (
            "\n\nKnown preferences for this user (use them when the request is "
            "about matching their taste or recommendations):\n" + memory_context
        )

    result = run_agent_with_retry(
        _get_music_agent,
        [SystemMessage(content=system_text), HumanMessage(content=question)],
    )

    messages = result["messages"]
    tools_used: list[str] = []
    for msg in messages:
        for call in getattr(msg, "tool_calls", None) or []:
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
            if name:
                tools_used.append(name)

    answer = messages[-1].content if messages else "I couldn't find an answer."
    return answer, tools_used, _extract_requested(messages)
