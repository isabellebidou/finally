"""Portfolio service, shared by the REST routes and the chat assistant."""

from __future__ import annotations

import sqlite3

from app import state
from app.db import connect, now_iso
from app.errors import InvalidInputError, TradeError
from app.tracking import sync_ticker, validate_ticker

QTY_DECIMALS = 6
QTY_EPSILON = 1e-6


def _valuation(conn: sqlite3.Connection) -> dict:
    cash = conn.execute("SELECT cash_balance FROM users_profile WHERE id = 1").fetchone()[0]
    rows = conn.execute("SELECT ticker, quantity, avg_cost FROM positions ORDER BY ticker")
    positions = []
    for ticker, qty, avg_cost in rows.fetchall():
        price = state.price_cache.get_price(ticker)
        value_price = price if price is not None else avg_cost  # unpriced: valued at cost
        market_value = qty * value_price
        pnl = market_value - qty * avg_cost
        positions.append(
            {
                "ticker": ticker,
                "quantity": qty,
                "avg_cost": round(avg_cost, 4),
                "current_price": price,
                "market_value": round(market_value, 2),
                "unrealized_pnl": round(pnl, 2),
                "pnl_percent": round((value_price - avg_cost) / avg_cost * 100, 2)
                if avg_cost
                else 0.0,
            }
        )
    total = cash + sum(p["market_value"] for p in positions)
    return {
        "cash_balance": round(cash, 2),
        "total_value": round(total, 2),
        "unrealized_pnl": round(sum(p["unrealized_pnl"] for p in positions), 2),
        "positions": positions,
    }


def _snapshot(conn: sqlite3.Connection) -> None:
    total = _valuation(conn)["total_value"]
    conn.execute(
        "INSERT INTO portfolio_snapshots (total_value, recorded_at) VALUES (?, ?)",
        (total, now_iso()),
    )


def get_portfolio() -> dict:
    with connect() as conn:
        return _valuation(conn)


def record_snapshot() -> None:
    with connect() as conn:
        _snapshot(conn)


def get_history(limit: int = 500) -> list[dict]:
    """Latest `limit` snapshots, oldest first."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT total_value, recorded_at FROM "
            "(SELECT * FROM portfolio_snapshots ORDER BY id DESC LIMIT ?) ORDER BY id",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def _validate(ticker: str, side: str, quantity: float) -> tuple[str, str, float]:
    ticker = validate_ticker(ticker)
    side = (side or "").strip().lower()
    if side not in ("buy", "sell"):
        raise InvalidInputError(f"Invalid side '{side}': must be 'buy' or 'sell'")
    try:
        qty = round(float(quantity), QTY_DECIMALS)
    except (TypeError, ValueError):
        raise InvalidInputError(f"Invalid quantity '{quantity}'") from None
    if not qty > 0:
        raise InvalidInputError("Quantity must be positive")
    return ticker, side, qty


def _apply(conn: sqlite3.Connection, ticker: str, side: str, qty: float, price: float) -> int:
    """Write cash, position, trade and snapshot. Returns the trade id."""
    cash = conn.execute("SELECT cash_balance FROM users_profile WHERE id = 1").fetchone()[0]
    pos = conn.execute(
        "SELECT quantity, avg_cost FROM positions WHERE ticker = ?", (ticker,)
    ).fetchone()
    held, avg_cost = (pos[0], pos[1]) if pos else (0.0, 0.0)
    now = now_iso()
    cost = qty * price

    if side == "buy":
        if cost > cash + 1e-9:
            raise TradeError(f"Insufficient cash: need ${cost:,.2f}, have ${cash:,.2f}")
        new_qty = round(held + qty, QTY_DECIMALS)
        new_avg = (held * avg_cost + cost) / new_qty
        conn.execute(
            "INSERT INTO positions (ticker, quantity, avg_cost, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(ticker) DO UPDATE SET quantity = excluded.quantity, "
            "avg_cost = excluded.avg_cost, updated_at = excluded.updated_at",
            (ticker, new_qty, new_avg, now),
        )
        cash -= cost
    else:
        if qty > held + QTY_EPSILON:
            raise TradeError(f"Insufficient shares: have {held:g} {ticker}, tried to sell {qty:g}")
        remaining = round(held - qty, QTY_DECIMALS)
        if remaining <= QTY_EPSILON:
            conn.execute("DELETE FROM positions WHERE ticker = ?", (ticker,))
        else:
            conn.execute(
                "UPDATE positions SET quantity = ?, updated_at = ? WHERE ticker = ?",
                (remaining, now, ticker),
            )
        cash += cost

    conn.execute("UPDATE users_profile SET cash_balance = ? WHERE id = 1", (cash,))
    cur = conn.execute(
        "INSERT INTO trades (ticker, side, quantity, price, executed_at) VALUES (?, ?, ?, ?, ?)",
        (ticker, side, qty, price, now),
    )
    _snapshot(conn)
    return cur.lastrowid


async def execute_trade(ticker: str, side: str, quantity: float) -> dict:
    """Market order at the cached price, written in one transaction.

    Raises InvalidInputError (bad input) or TradeError (business rule).
    """
    ticker, side, qty = _validate(ticker, side, quantity)
    price = state.price_cache.get_price(ticker)
    if price is None:
        raise TradeError(f"No price available for {ticker}")
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        trade_id = _apply(conn, ticker, side, qty, price)
        trade = dict(conn.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone())
        portfolio = _valuation(conn)
    await sync_ticker(ticker)  # a closed, unwatched position stops being tracked
    return {"trade": trade, "portfolio": portfolio}
