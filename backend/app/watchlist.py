"""Persistent watchlist API and market data tracking updates."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, field_validator

from app.database import utc_now


class WatchlistRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{1,5}", value):
            raise ValueError("ticker must contain 1 to 5 letters")
        return value


def create_watchlist_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/watchlist")
    def get_watchlist(request: Request) -> list[dict[str, Any]]:
        with request.app.state.database.connection() as connection:
            tickers = connection.execute(
                "SELECT ticker FROM watchlist ORDER BY ticker"
            ).fetchall()
        price_cache = request.app.state.price_cache
        return [
            {"ticker": row[0], "price": price_cache.get_price(row[0])}
            for row in tickers
        ]

    @router.post("/api/watchlist")
    async def add_ticker(body: WatchlistRequest, request: Request) -> dict[str, Any]:
        with request.app.state.database.connection(immediate=True) as connection:
            connection.execute(
                "INSERT OR IGNORE INTO watchlist (ticker, added_at) VALUES (?, ?)",
                (body.ticker, utc_now()),
            )

        source = request.app.state.market_data_source
        if body.ticker not in source.get_tickers():
            await source.add_ticker(body.ticker)
        return {
            "ticker": body.ticker,
            "price": request.app.state.price_cache.get_price(body.ticker),
        }

    @router.delete("/api/watchlist/{ticker}", status_code=204)
    async def remove_ticker(ticker: str, request: Request) -> Response:
        ticker = ticker.strip().upper()
        if not re.fullmatch(r"[A-Z]{1,5}", ticker):
            raise HTTPException(status_code=422, detail="ticker must contain 1 to 5 letters")
        with request.app.state.database.connection(immediate=True) as connection:
            connection.execute("DELETE FROM watchlist WHERE ticker = ?", (ticker,))
            is_held = connection.execute(
                "SELECT 1 FROM positions WHERE ticker = ?", (ticker,)
            ).fetchone() is not None

        source = request.app.state.market_data_source
        if not is_held and ticker in source.get_tickers():
            await source.remove_ticker(ticker)
        return Response(status_code=204)

    return router
