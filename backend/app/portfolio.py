"""Portfolio valuation and simulated market-order endpoints."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TradeRequest(BaseModel):
    """A market order for the single simulated portfolio."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    quantity: float = Field(gt=0)
    side: str

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{1,5}", value):
            raise ValueError("ticker must contain 1 to 5 letters")
        return value

    @field_validator("quantity", mode="before")
    @classmethod
    def replace_non_finite_numeric_input(cls, value: Any) -> Any:
        # Python's JSON parser accepts 1e999 as float('inf'). Keeping that value
        # in a Pydantic error can make FastAPI fail while serializing its 422
        # response, so turn it into a safely serializable type error instead.
        if isinstance(value, (int, float)):
            try:
                if not math.isfinite(float(value)):
                    return None
            except OverflowError:
                return None
        return value

    @field_validator("quantity")
    @classmethod
    def require_finite_quantity(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("quantity must be finite")
        rounded = round(value, 6)
        if rounded <= 0:
            raise ValueError("quantity must be at least 0.000001")
        return rounded

    @field_validator("side")
    @classmethod
    def normalize_side(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"buy", "sell"}:
            raise ValueError("side must be 'buy' or 'sell'")
        return value


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _portfolio(connection: Any, price_cache: Any) -> dict[str, Any]:
    profile = connection.execute(
        "SELECT cash_balance FROM users_profile WHERE id = 1"
    ).fetchone()
    if profile is None:
        # Database.initialize() creates the profile. Treat its absence as a
        # server configuration problem rather than silently recreating state.
        raise RuntimeError("portfolio profile is missing; initialize the database first")

    cash_balance = float(profile[0])
    rows = connection.execute(
        "SELECT ticker, quantity, avg_cost FROM positions ORDER BY ticker"
    ).fetchall()
    positions: list[dict[str, Any]] = []
    total_market_value = 0.0
    total_unrealized_pnl = 0.0

    for row in rows:
        ticker = str(row[0])
        quantity = float(row[1])
        avg_cost = float(row[2])
        cached_price = price_cache.get_price(ticker)
        current_price = float(cached_price) if cached_price is not None else avg_cost
        market_value = quantity * current_price
        cost_basis = quantity * avg_cost
        unrealized_pnl = market_value - cost_basis
        pnl_percent = unrealized_pnl / cost_basis * 100 if cost_basis else 0.0
        total_market_value += market_value
        total_unrealized_pnl += unrealized_pnl
        positions.append(
            {
                "ticker": ticker,
                "quantity": quantity,
                "avg_cost": avg_cost,
                "current_price": current_price,
                "market_value": market_value,
                "unrealized_pnl": unrealized_pnl,
                "pnl_percent": pnl_percent,
            }
        )

    return {
        "cash_balance": cash_balance,
        "total_value": cash_balance + total_market_value,
        "unrealized_pnl": total_unrealized_pnl,
        "positions": positions,
    }


def record_portfolio_snapshot(database: Any, price_cache: Any) -> None:
    """Persist the current portfolio value for the periodic history task."""
    with database.connection() as connection:
        portfolio = _portfolio(connection, price_cache)
        connection.execute(
            "INSERT INTO portfolio_snapshots (total_value, recorded_at) VALUES (?, ?)",
            (portfolio["total_value"], _now_iso()),
        )


async def execute_trade_order(database: Any, price_cache: Any, source: Any, body: TradeRequest) -> dict[str, Any]:
    """Execute a validated paper order and keep market-data subscriptions in sync."""
    price = price_cache.get_price(body.ticker)
    if price is None:
        raise HTTPException(status_code=400, detail=f"No price available for {body.ticker}")
    price = float(price)
    if not math.isfinite(price) or price <= 0:
        raise HTTPException(status_code=400, detail=f"No valid price available for {body.ticker}")

    timestamp = _now_iso()
    try:
        with database.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            profile = connection.execute("SELECT cash_balance FROM users_profile WHERE id = 1").fetchone()
            if profile is None:
                raise RuntimeError("portfolio profile is missing; initialize the database first")
            cash_balance = float(profile[0])
            position = connection.execute(
                "SELECT quantity, avg_cost FROM positions WHERE ticker = ?", (body.ticker,)
            ).fetchone()
            existing_quantity = float(position[0]) if position else 0.0
            avg_cost = float(position[1]) if position else 0.0
            quantity = body.quantity
            notional = quantity * price
            if body.side == "buy":
                if notional > cash_balance + 1e-9:
                    raise HTTPException(status_code=400, detail="Insufficient cash")
                new_quantity = round(existing_quantity + quantity, 6)
                new_avg_cost = (existing_quantity * avg_cost + quantity * price) / new_quantity
                connection.execute("UPDATE users_profile SET cash_balance = ? WHERE id = 1", (cash_balance - notional,))
                connection.execute(
                    """INSERT INTO positions (ticker, quantity, avg_cost, updated_at) VALUES (?, ?, ?, ?)
                       ON CONFLICT(ticker) DO UPDATE SET quantity=excluded.quantity,
                       avg_cost=excluded.avg_cost, updated_at=excluded.updated_at""",
                    (body.ticker, new_quantity, new_avg_cost, timestamp),
                )
            else:
                if existing_quantity + 1e-6 < quantity:
                    raise HTTPException(status_code=400, detail="Insufficient shares")
                new_quantity = round(existing_quantity - quantity, 6)
                connection.execute("UPDATE users_profile SET cash_balance = ? WHERE id = 1", (cash_balance + notional,))
                if new_quantity <= 1e-6:
                    connection.execute("DELETE FROM positions WHERE ticker = ?", (body.ticker,))
                else:
                    connection.execute("UPDATE positions SET quantity = ?, updated_at = ? WHERE ticker = ?", (new_quantity, timestamp, body.ticker))
            cursor = connection.execute(
                "INSERT INTO trades (ticker, side, quantity, price, executed_at) VALUES (?, ?, ?, ?, ?)",
                (body.ticker, body.side, quantity, price, timestamp),
            )
            trade = {"id": cursor.lastrowid, "ticker": body.ticker, "side": body.side,
                     "quantity": quantity, "price": price, "executed_at": timestamp}
            current = _portfolio(connection, price_cache)
            connection.execute("INSERT INTO portfolio_snapshots (total_value, recorded_at) VALUES (?, ?)", (current["total_value"], timestamp))
            connection.commit()
    except HTTPException:
        raise

    with database.connection() as connection:
        watched = connection.execute("SELECT 1 FROM watchlist WHERE ticker = ?", (body.ticker,)).fetchone() is not None
        held = connection.execute("SELECT 1 FROM positions WHERE ticker = ?", (body.ticker,)).fetchone() is not None
    tracked = body.ticker in source.get_tickers()
    if (watched or held) and not tracked:
        await source.add_ticker(body.ticker)
    elif not watched and not held and tracked:
        await source.remove_ticker(body.ticker)
    return {"trade": trade, "portfolio": current}


def create_portfolio_router() -> APIRouter:
    """Create the portfolio router; app state supplies the DB and price cache."""

    router = APIRouter()

    @router.get("/api/portfolio")
    def get_portfolio(request: Request) -> dict[str, Any]:
        database = request.app.state.database
        with database.connection() as connection:
            return _portfolio(connection, request.app.state.price_cache)

    @router.post("/api/portfolio/trade")
    async def execute_trade(body: TradeRequest, request: Request) -> dict[str, Any]:
        database = request.app.state.database
        price_cache = request.app.state.price_cache
        price = price_cache.get_price(body.ticker)
        if price is None:
            raise HTTPException(status_code=400, detail=f"No price available for {body.ticker}")
        price = float(price)
        if not math.isfinite(price) or price <= 0:
            raise HTTPException(status_code=400, detail=f"No valid price available for {body.ticker}")

        timestamp = _now_iso()
        try:
            with database.connection() as connection:
                # Acquire the write lock before reading cash/positions so two
                # concurrent orders cannot both spend the same balance/shares.
                connection.execute("BEGIN IMMEDIATE")
                profile = connection.execute(
                    "SELECT cash_balance FROM users_profile WHERE id = 1"
                ).fetchone()
                if profile is None:
                    raise RuntimeError("portfolio profile is missing; initialize the database first")
                cash_balance = float(profile[0])
                position = connection.execute(
                    "SELECT quantity, avg_cost FROM positions WHERE ticker = ?",
                    (body.ticker,),
                ).fetchone()
                existing_quantity = float(position[0]) if position else 0.0
                avg_cost = float(position[1]) if position else 0.0
                quantity = body.quantity
                notional = quantity * price

                if body.side == "buy":
                    if notional > cash_balance + 1e-9:
                        raise HTTPException(status_code=400, detail="Insufficient cash")
                    new_quantity = round(existing_quantity + quantity, 6)
                    new_avg_cost = (
                        (existing_quantity * avg_cost + quantity * price) / new_quantity
                    )
                    connection.execute(
                        "UPDATE users_profile SET cash_balance = ? WHERE id = 1",
                        (cash_balance - notional,),
                    )
                    connection.execute(
                        """INSERT INTO positions (ticker, quantity, avg_cost, updated_at)
                           VALUES (?, ?, ?, ?)
                           ON CONFLICT(ticker) DO UPDATE SET
                             quantity = excluded.quantity,
                             avg_cost = excluded.avg_cost,
                             updated_at = excluded.updated_at""",
                        (body.ticker, new_quantity, new_avg_cost, timestamp),
                    )
                else:
                    if existing_quantity + 1e-6 < quantity:
                        raise HTTPException(status_code=400, detail="Insufficient shares")
                    new_quantity = round(existing_quantity - quantity, 6)
                    connection.execute(
                        "UPDATE users_profile SET cash_balance = ? WHERE id = 1",
                        (cash_balance + notional,),
                    )
                    if new_quantity <= 1e-6:
                        connection.execute("DELETE FROM positions WHERE ticker = ?", (body.ticker,))
                    else:
                        connection.execute(
                            "UPDATE positions SET quantity = ?, updated_at = ? WHERE ticker = ?",
                            (new_quantity, timestamp, body.ticker),
                        )

                cursor = connection.execute(
                    """INSERT INTO trades (ticker, side, quantity, price, executed_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (body.ticker, body.side, quantity, price, timestamp),
                )
                trade = {
                    "id": cursor.lastrowid,
                    "ticker": body.ticker,
                    "side": body.side,
                    "quantity": quantity,
                    "price": price,
                    "executed_at": timestamp,
                }

                current = _portfolio(connection, price_cache)
                connection.execute(
                    "INSERT INTO portfolio_snapshots (total_value, recorded_at) VALUES (?, ?)",
                    (current["total_value"], timestamp),
                )
                connection.commit()
        except HTTPException:
            # Database.connection() rolls back and closes the connection when
            # an exception leaves its context.
            raise

        with database.connection() as connection:
            is_watched = connection.execute(
                "SELECT 1 FROM watchlist WHERE ticker = ?", (body.ticker,)
            ).fetchone() is not None
            is_held = connection.execute(
                "SELECT 1 FROM positions WHERE ticker = ?", (body.ticker,)
            ).fetchone() is not None
        source = request.app.state.market_data_source
        is_tracked = body.ticker in source.get_tickers()
        if (is_watched or is_held) and not is_tracked:
            await source.add_ticker(body.ticker)
        elif not is_watched and not is_held and is_tracked:
            await source.remove_ticker(body.ticker)

        return {"trade": trade, "portfolio": current}

    @router.get("/api/portfolio/history")
    def get_portfolio_history(request: Request) -> list[dict[str, Any]]:
        database = request.app.state.database
        with database.connection() as connection:
            rows = connection.execute(
                """SELECT total_value, recorded_at FROM (
                     SELECT id, total_value, recorded_at
                     FROM portfolio_snapshots ORDER BY id DESC LIMIT 500
                   ) ORDER BY id ASC"""
            ).fetchall()
        return [{"total_value": float(row[0]), "recorded_at": row[1]} for row in rows]

    return router
