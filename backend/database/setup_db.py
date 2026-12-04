"""Download and build the Chinook database on first run."""
from __future__ import annotations

import os
import sqlite3
import ssl
import urllib.request

from utils.config import CHINOOK_SQL_URL, DB_DOWNLOAD_TIMEOUT, DB_PATH

def _make_ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()

def database_exists() -> bool:
    if not os.path.exists(DB_PATH):
        return False
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='Customer'"
        )
        ok = cur.fetchone() is not None
        conn.close()
        return ok
    except sqlite3.Error:
        return False

def initialize_database(force: bool = False) -> str:
    if database_exists() and not force:
        return DB_PATH

    print("Downloading Chinook database script...")
    ssl_context = _make_ssl_context()
    with urllib.request.urlopen(
        CHINOOK_SQL_URL, timeout=DB_DOWNLOAD_TIMEOUT, context=ssl_context
    ) as response:
        sql_script = response.read().decode("utf-8", errors="ignore")

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    print("Building chinook.db ...")
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.executescript(sql_script)
        conn.commit()
    finally:
        conn.close()

    if not database_exists():
        raise RuntimeError("Chinook database initialisation failed.")

    print(f"Database ready at {DB_PATH}")
    return DB_PATH

if __name__ == "__main__":
    initialize_database(force=True)
