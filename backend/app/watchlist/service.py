"""Watchlist service, shared by the REST routes and the chat assistant."""

from __future__ import annotations

from app import state
from app.db import connect, now_iso
from app.tracking import sync_ticker, validate_ticker


def list_watchlist() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT ticker FROM watchlist ORDER BY added_at, rowid").fetchall()
    return [{"ticker": r[0], "price": state.price_cache.get_price(r[0])} for r in rows]


async def add_to_watchlist(ticker: str) -> dict:
    """Idempotent. Raises InvalidInputError on a bad symbol."""
    ticker = validate_ticker(ticker)
    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (ticker, added_at) VALUES (?, ?)", (ticker, now_iso())
        )
    await sync_ticker(ticker)
    return {"ticker": ticker, "price": state.price_cache.get_price(ticker)}


async def remove_from_watchlist(ticker: str) -> None:
    """Idempotent. A held ticker stays tracked. Raises InvalidInputError on a bad symbol."""
    ticker = validate_ticker(ticker)
    with connect() as conn:
        conn.execute("DELETE FROM watchlist WHERE ticker = ?", (ticker,))
    await sync_ticker(ticker)
