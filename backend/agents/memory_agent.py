"""Music-preference memory, saved in memory.db so it survives restarts.

Preferences are keyed by customer once verified, else by session. On verify we
migrate the session's prefs onto the customer key. Each turn the LLM extracts any
newly stated likes and merges them in.

Storage is in database/memory_db.py: every function here loads a value,
changes it, and saves it back.
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from database import memory_db
from utils.config import LLMBusyError, run_structured_with_retry

PREFS = "preferences"   # namespaces in the memory table
EXPLORED = "explored"

def customer_key(customer_id) -> str:
    return f"customer:{customer_id}"

def session_key(thread_id: str) -> str:
    return f"session:{thread_id}"

class ExtractedPreferences(BaseModel):
    favorite_genre: Optional[str] = Field(
        default=None, description="A music genre the user says they like."
    )
    favorite_artist: Optional[str] = Field(
        default=None, description="An artist/band the user says they like."
    )
    liked_songs: List[str] = Field(
        default_factory=list,
        description="Specific song titles the user says they like or enjoyed.",
    )

_PREF_SYSTEM = (
    "You extract a user's MUSIC PREFERENCES from their message. Only capture "
    "genuine likes/preferences they state about music (a genre they like, an "
    "artist/band they like, or specific songs they enjoy). Capture a value ONLY "
    "when the user expresses liking/enjoyment. Do NOT capture things they are "
    "merely asking about or searching for.\n"
    "Examples:\n"
    "- 'I love jazz' -> favorite_genre = 'Jazz'.\n"
    "- 'My favorite band is Metallica' -> favorite_artist = 'Metallica'.\n"
    "- 'Do you have any albums by Metallica?' -> nothing (it's a question, not a "
    "preference).\n"
    "- 'What songs are in the Rock genre?' -> nothing.\n"
    "If they express no preference, leave every field null. Never invent values "
    "and never output the literal word 'null' as a value."
)

_JUNK_VALUES = {"", "null", "none", "n/a", "na", "unknown", "undefined", "nil"}

def _clean(value) -> str | None:
    if not value:
        return None
    text = str(value).strip()
    return None if text.lower() in _JUNK_VALUES else text

def _empty() -> dict:
    return {"favorite_genre": None, "favorite_artist": None, "liked_songs": []}

# Per-session record of what artist/genre the user just browsed.
def _empty_explored() -> dict:
    return {"artist": None, "genre": None}

def record_request(thread_id: str, artist: str | None = None, genre: str | None = None) -> dict:
    ex = get_explored(thread_id)
    artist = _clean(artist)
    genre = _clean(genre)
    if artist:
        ex["artist"] = artist
    if genre:
        ex["genre"] = genre
    if artist or genre:
        memory_db.save(EXPLORED, thread_id, ex)
    return ex

def get_explored(thread_id: str) -> dict:
    return {**_empty_explored(), **(memory_db.load(EXPLORED, thread_id) or {})}

def clear_explored(thread_id: str) -> None:
    memory_db.delete(EXPLORED, thread_id)

def get_memory(key: str) -> dict:
    """The saved preferences for a key (empty if none). Nothing is written:
    change the returned dict and pass it to _save_memory to keep it."""
    saved = memory_db.load(PREFS, key) or {}
    return {**_empty(), **saved}

# The API's name for a read-only look; get_memory never writes either.
peek_memory = get_memory

def _save_memory(key: str, mem: dict) -> None:
    memory_db.save(PREFS, key, mem)

def reset_memory(key: str) -> None:
    memory_db.delete(PREFS, key)

def migrate_session_to_customer(thread_id: str, customer_id) -> None:
    # Keep prefs stated before the user identified themselves.
    s_key = session_key(thread_id)
    session_mem = get_memory(s_key)
    if not has_preferences(session_mem):
        return
    c_key = customer_key(customer_id)
    customer_mem = get_memory(c_key)
    if session_mem.get("favorite_genre"):
        customer_mem["favorite_genre"] = session_mem["favorite_genre"]
    if session_mem.get("favorite_artist"):
        customer_mem["favorite_artist"] = session_mem["favorite_artist"]
    for song in session_mem.get("liked_songs", []):
        if song not in customer_mem["liked_songs"]:
            customer_mem["liked_songs"].append(song)
    _save_memory(c_key, customer_mem)
    reset_memory(s_key)

def update_memory_from_text(key: str, text: str) -> dict:
    mem = get_memory(key)
    try:
        prefs = run_structured_with_retry(
            ExtractedPreferences, [("system", _PREF_SYSTEM), ("human", text)]
        )
    except LLMBusyError:
        raise  # every model is rate limited: the visitor sees "the demo is busy"
    except Exception:
        return mem
    if prefs is None:
        return mem

    before = dict(mem, liked_songs=list(mem["liked_songs"]))
    genre = _clean(prefs.favorite_genre)
    artist = _clean(prefs.favorite_artist)
    if genre:
        mem["favorite_genre"] = genre
    if artist:
        mem["favorite_artist"] = artist
    for song in prefs.liked_songs:
        cleaned = _clean(song)
        if cleaned and cleaned not in mem["liked_songs"]:
            mem["liked_songs"].append(cleaned)

    if mem != before:  # only write when something new was learned
        _save_memory(key, mem)
    return mem

def has_preferences(mem: dict) -> bool:
    return bool(mem.get("favorite_genre") or mem.get("favorite_artist") or mem.get("liked_songs"))

def format_memory(mem: dict) -> str:
    parts = []
    if mem.get("favorite_genre"):
        parts.append(f"Favorite genre: {mem['favorite_genre']}")
    if mem.get("favorite_artist"):
        parts.append(f"Favorite artist: {mem['favorite_artist']}")
    if mem.get("liked_songs"):
        parts.append("Liked songs: " + ", ".join(mem["liked_songs"]))
    return " | ".join(parts)

def render_memory(pref_key: str, thread_id: str) -> str:
    # What the Music agent sees: long-term prefs + this session's browsing.
    parts = []
    base = format_memory(get_memory(pref_key))
    if base:
        parts.append(base)
    ex = get_explored(thread_id)
    if ex.get("artist"):
        parts.append(f"Recently explored artist: {ex['artist']}")
    if ex.get("genre"):
        parts.append(f"Recently explored genre: {ex['genre']}")
    return " | ".join(parts)
