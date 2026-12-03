"""SQLite persistence for FinAlly's single-user portfolio."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

DEFAULT_WATCHLIST = (
    "AAPL",
    "GOOGL",
    "MSFT",
    "AMZN",
    "TSLA",
    "NVDA",
    "META",
    "JPM",
    "V",
    "NFLX",
)


def default_database_path() -> Path:
    """Return DB_PATH when configured, otherwise the repo's ``db/finally.db``."""
    configured = os.environ.get("DB_PATH")
    if configured:
        return Path(configured).expanduser()
    return Path(__file__).resolve().parents[2] / "db" / "finally.db"


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp suitable for persisted records."""
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Small connection manager that owns schema initialization and seed data.

    Each operation gets its own SQLite connection. Set ``immediate=True`` for
    read-modify-write transactions (such as trades) so concurrent callers
    serialize before reading balances.
    """

    def __init__(self, path: str | os.PathLike[str] | None = None) -> None:
        self.path = Path(path).expanduser() if path is not None else default_database_path()

    @contextmanager
    def connection(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        """Yield a connection, committing on success and rolling back on error."""
        if str(self.path) == ":memory:":
            connection = sqlite3.connect(":memory:", timeout=10.0)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            if immediate:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create missing tables and insert defaults without overwriting data."""
        with self.connection(immediate=True) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users_profile (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    cash_balance REAL NOT NULL DEFAULT 10000.0
                        CHECK (cash_balance >= 0),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS watchlist (
                    ticker TEXT PRIMARY KEY,
                    added_at TEXT NOT NULL,
                    CHECK (length(ticker) BETWEEN 1 AND 5)
                );

                CREATE TABLE IF NOT EXISTS positions (
                    ticker TEXT PRIMARY KEY,
                    quantity REAL NOT NULL CHECK (quantity > 0),
                    avg_cost REAL NOT NULL CHECK (avg_cost >= 0),
                    updated_at TEXT NOT NULL,
                    CHECK (length(ticker) BETWEEN 1 AND 5)
                );

                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
                    quantity REAL NOT NULL CHECK (quantity > 0),
                    price REAL NOT NULL CHECK (price > 0),
                    executed_at TEXT NOT NULL,
                    CHECK (length(ticker) BETWEEN 1 AND 5)
                );

                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    total_value REAL NOT NULL CHECK (total_value >= 0),
                    recorded_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    actions TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )
            timestamp = utc_now()
            profile_seed = connection.execute(
                "INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at) "
                "VALUES (1, 10000.0, ?)",
                (timestamp,),
            )
            # Seed the defaults only when the database is first created. On
            # later launches an intentionally removed default ticker must stay
            # removed, and custom entries must remain intact.
            if profile_seed.rowcount:
                connection.executemany(
                    "INSERT OR IGNORE INTO watchlist (ticker, added_at) VALUES (?, ?)",
                    ((ticker, timestamp) for ticker in DEFAULT_WATCHLIST),
                )
