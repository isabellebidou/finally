"""FastAPI application entry point."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI

from app.database import Database
from app.market import PriceCache, create_market_data_source, create_stream_router
from app.portfolio import create_portfolio_router, record_portfolio_snapshot

logger = logging.getLogger(__name__)


def create_app(
    db_path: str | Path | None = None,
    *,
    price_cache: PriceCache | None = None,
) -> FastAPI:
    """Create the application, optionally using an isolated DB/cache for tests."""
    resolved_db_path = db_path or os.environ.get("DB_PATH")
    if resolved_db_path is None:
        resolved_db_path = Path(__file__).resolve().parents[2] / "db" / "finally.db"

    cache = price_cache or PriceCache()
    database = Database(resolved_db_path)

    async def snapshot_loop() -> None:
        while True:
            await asyncio.sleep(60)
            try:
                record_portfolio_snapshot(database, cache)
            except Exception:
                logger.exception("Could not record portfolio snapshot")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database.initialize()
        app.state.database = database
        app.state.price_cache = cache
        source = create_market_data_source(cache)
        with database.connection() as connection:
            rows = connection.execute(
                "SELECT ticker FROM watchlist UNION SELECT ticker FROM positions ORDER BY ticker"
            ).fetchall()
        await source.start([row[0] for row in rows])
        snapshot_task = asyncio.create_task(snapshot_loop(), name="portfolio-snapshots")
        try:
            yield
        finally:
            snapshot_task.cancel()
            try:
                await snapshot_task
            except asyncio.CancelledError:
                pass
            await source.stop()

    app = FastAPI(title="FinAlly API", lifespan=lifespan)
    app.include_router(create_portfolio_router())
    app.include_router(create_stream_router(cache))

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
