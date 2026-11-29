"""Tracked tickers = watchlist union open positions; validation helpers."""

from __future__ import annotations

import re

from app import state
from app.db import connect
from app.errors import InvalidInputError
from app.market import normalize_ticker

TICKER_RE = re.compile(r"^[A-Z]{1,5}$")


def validate_ticker(raw: str) -> str:
    ticker = normalize_ticker(raw or "")
    if not TICKER_RE.match(ticker):
        raise InvalidInputError(f"Invalid ticker '{raw}': must be 1-5 letters")
    return ticker


def tracked_tickers() -> list[str]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ticker FROM watchlist UNION SELECT ticker FROM positions ORDER BY 1"
        ).fetchall()
    return [r[0] for r in rows]


def is_tracked(ticker: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM watchlist WHERE ticker = ? UNION SELECT 1 FROM positions WHERE ticker = ?",
            (ticker, ticker),
        ).fetchone()
    return row is not None


async def sync_ticker(ticker: str) -> None:
    """Start or stop tracking `ticker` in the market source to match the DB."""
    if state.market is None:
        return
    if is_tracked(ticker):
        await state.market.add_ticker(ticker)
    else:
        await state.market.remove_ticker(ticker)
