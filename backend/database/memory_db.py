"""Persistent memory: everything the assistant remembers, saved in memory.db.

Before, all of this lived in Python dictionaries and vanished whenever the
server restarted. Now it is kept in a SQLite file (MEMORY_DB_PATH, default
backend/memory.db), separate from the Chinook sample data in chinook.db:

  * conversations: LangGraph's SqliteSaver checkpointer stores each thread's
    full state after every step (messages, verification, parked questions).
  * preferences and recently explored artist/genre: a small key-value table,
    `memory`, managed by the functions below.

memory.db holds customers' conversations: keep it out of git (see .gitignore).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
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
