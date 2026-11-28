"""FinAlly live market data demo server.

A minimal FastAPI app that wires the market data subsystem the way
planning/MARKET_INTERFACE.md section 3 describes, and serves a single-page
browser dashboard on top of the real SSE stream.

The watchlist here is in memory only (no database); its routes follow the
GET/POST/DELETE /api/watchlist contract from PLAN.md section 8.

Run:  cd backend && uv run python -m demo   →   http://localhost:8000
"""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.market import (
    MarketDataSource,
    PriceCache,
    create_market_data_source,
    create_stream_router,
    normalize_ticker,
)
from app.market.massive_client import MassiveDataSource
from app.market.seed_prices import SEED_PRICES

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_TICKERS = list(SEED_PRICES)
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")


class TickerIn(BaseModel):
    ticker: str


def create_app(source_factory=create_market_data_source) -> FastAPI:
    """Build the demo app. `source_factory(cache)` is injectable for tests."""
    cache = PriceCache()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        source = source_factory(cache)
        await source.start(DEFAULT_TICKERS)
        app.state.market = source
        yield
        await source.stop()

    app = FastAPI(title="FinAlly Market Data Demo", lifespan=lifespan)
    app.state.prices = cache
    app.include_router(create_stream_router(cache))

    def market(request: Request) -> MarketDataSource:
        return request.app.state.market

    def validate(raw: str) -> str:
        ticker = normalize_ticker(raw)
        if not TICKER_RE.match(ticker):
            raise HTTPException(422, "Ticker must be 1-5 letters")
        return ticker

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/demo/info")
    async def info(request: Request) -> dict:
        src = market(request)
        if isinstance(src, MassiveDataSource):
            name = "massive-eod" if src.eod_mode else "massive"
        else:
            name = "simulator"
        return {"source": name, "tickers": len(src.get_tickers())}

    @app.get("/api/watchlist")
    async def get_watchlist(request: Request) -> list[dict]:
        return [{"ticker": t, "price": cache.get_price(t)} for t in market(request).get_tickers()]

    @app.post("/api/watchlist")
    async def add_ticker(body: TickerIn, request: Request) -> dict:
        ticker = validate(body.ticker)
        await market(request).add_ticker(ticker)  # idempotent
        return {"ticker": ticker, "price": cache.get_price(ticker)}

    @app.delete("/api/watchlist/{ticker}", status_code=204)
    async def remove_ticker(ticker: str, request: Request) -> Response:
        ticker = validate(ticker)
        await market(request).remove_ticker(ticker)  # idempotent
        return Response(status_code=204)

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
