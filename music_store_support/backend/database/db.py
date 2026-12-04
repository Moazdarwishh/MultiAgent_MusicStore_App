"""SQLite helpers. Queries use bound parameters, so they're injection-safe."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterable

from utils.config import DB_PATH

@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def run_query(query: str, params: Iterable[Any] = ()) -> list[dict]:
    with get_connection() as conn:
        cursor = conn.execute(query, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

def run_scalar(query: str, params: Iterable[Any] = ()):
    rows = run_query(query, params)
    if not rows:
        return None
    return next(iter(rows[0].values()))
