"""Persistent memory: everything the assistant remembers, saved in memory.db.

Before, all of this lived in Python dictionaries and vanished whenever the
server restarted. Now it is kept in a SQLite file (MEMORY_DB_PATH, default
backend/memory.db), separate from the Chinook sample data in chinook.db:

  * conversations: LangGraph's SqliteSaver checkpointer stores each thread's
    full state after every step (messages, verification, parked questions).
  * preferences and recently explored artist/genre: a small key-value table,
    `memory`, managed by the functions below.

memory.db holds customers' conversations: keep it out of git (see .gitignore).
delete_older_than() removes old data (see MEMORY_RETENTION_DAYS).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from langgraph.checkpoint.sqlite import SqliteSaver

from utils.config import MEMORY_DB_PATH


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(MEMORY_DB_PATH) or ".", exist_ok=True)
    # check_same_thread=False: FastAPI handles requests on several threads.
    # That is safe here because every use of a connection holds a lock.
    conn = sqlite3.connect(MEMORY_DB_PATH, check_same_thread=False, timeout=10)
    # WAL mode lets one writer and many readers work at the same time.
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


# ---------- Conversations (LangGraph checkpointer) ----------

@lru_cache(maxsize=1)
def get_checkpointer() -> SqliteSaver:
    """The checkpointer the workflow saves its state with. Created once."""
    saver = SqliteSaver(_connect())
    saver.setup()  # creates its tables the first time
    return saver


# ---------- Preferences and explored items (key-value table) ----------
# A separate connection from the checkpointer's, with its own lock, so the
# two never run statements in the middle of each other's transactions.

_lock = threading.Lock()


@lru_cache(maxsize=1)
def _kv_connection() -> sqlite3.Connection:
    conn = _connect()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memory (
            namespace  TEXT NOT NULL,   -- 'preferences' or 'explored'
            key        TEXT NOT NULL,   -- e.g. 'customer:3' or a thread id
            data       TEXT NOT NULL,   -- the value, as JSON
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (namespace, key)
        )
        """
    )
    conn.commit()
    return conn


def load(namespace: str, key: str) -> dict | None:
    """The saved value, or None if there is none."""
    with _lock:
        row = _kv_connection().execute(
            "SELECT data FROM memory WHERE namespace = ? AND key = ?", (namespace, key)
        ).fetchone()
    return json.loads(row[0]) if row else None


def save(namespace: str, key: str, data: dict) -> None:
    """Insert or replace a value."""
    with _lock:
        conn = _kv_connection()
        conn.execute(
            """
            INSERT INTO memory (namespace, key, data) VALUES (?, ?, ?)
            ON CONFLICT (namespace, key)
            DO UPDATE SET data = excluded.data, updated_at = datetime('now')
            """,
            (namespace, key, json.dumps(data, ensure_ascii=False)),
        )
        conn.commit()


def delete(namespace: str, key: str) -> None:
    with _lock:
        conn = _kv_connection()
        conn.execute("DELETE FROM memory WHERE namespace = ? AND key = ?", (namespace, key))
        conn.commit()


# ---------- Clean-up of old data ----------

def delete_older_than(days: int) -> tuple[int, int]:
    """Delete everything not used for `days` days.

    Returns (conversations deleted, preference/explored entries deleted).
    """
    # Conversations: LangGraph stamps every saved checkpoint with the time
    # ("ts"), so the latest checkpoint tells when the thread was last used.
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    saver = get_checkpointer()
    with saver.cursor(transaction=False) as cur:   # holds the saver's lock
        cur.execute("SELECT DISTINCT thread_id FROM checkpoints")
        thread_ids = [row[0] for row in cur.fetchall()]

    conversations = 0
    for thread_id in thread_ids:
        latest = saver.get_tuple({"configurable": {"thread_id": thread_id}})
        ts = latest.checkpoint.get("ts") if latest else None
        if ts and datetime.fromisoformat(ts) < cutoff:
            saver.delete_thread(thread_id)   # same as "New session" does
            conversations += 1

    # Preferences and explored items: the table records when each was saved.
    with _lock:
        conn = _kv_connection()
        cur = conn.execute(
            "DELETE FROM memory WHERE updated_at < datetime('now', ?)", (f"-{days} days",)
        )
        conn.commit()
        entries = cur.rowcount

    return conversations, entries
