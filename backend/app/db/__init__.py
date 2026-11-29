"""SQLite access: path resolution, connections, schema init and seed."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCHEMA = (Path(__file__).parent / "schema.sql").read_text()
DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]
DEFAULT_CASH = 10000.0


def db_path() -> Path:
    """DB_PATH env var, or <project root>/db/finally.db."""
    raw = os.environ.get("DB_PATH", "").strip()
    return Path(raw) if raw else PROJECT_ROOT / "db" / "finally.db"


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Connection that commits on success, rolls back on error, and closes."""
    conn = sqlite3.connect(db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create missing tables and seed defaults when the database is new."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT 1 FROM users_profile WHERE id = 1").fetchone():
            return
        now = now_iso()
        conn.execute(
            "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (1, ?, ?)",
            (DEFAULT_CASH, now),
        )
        conn.executemany(
            "INSERT INTO watchlist (ticker, added_at) VALUES (?, ?)",
            [(t, now) for t in DEFAULT_TICKERS],
        )
