"""FinAlly FastAPI app: lifespan, routers, error mapping, static frontend."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from app import state
from app.db import init_db
from app.errors import InvalidInputError, TradeError
from app.market import PriceCache, create_market_data_source, create_stream_router
from app.portfolio.service import record_snapshot
from app.routes import chat, portfolio, watchlist
from app.tracking import tracked_tickers

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
SNAPSHOT_SECONDS = 60.0


async def _snapshot_loop(interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            record_snapshot()
        except Exception:
            logger.exception("Portfolio snapshot failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    state.market = create_market_data_source(state.price_cache)
    await state.market.start(tracked_tickers())
    record_snapshot()
    task = asyncio.create_task(_snapshot_loop(SNAPSHOT_SECONDS), name="snapshot-loop")
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task
    await state.market.stop()
    state.market = None


def _static_file(path: str) -> Path | None:
    """Resolve a request path to a file in the Next.js export, if any."""
    root = STATIC_DIR.resolve()
    path = path.strip("/")
    candidates = [path, f"{path}.html", f"{path}/index.html"] if path else ["index.html"]
    for candidate in candidates:
        file = (root / candidate).resolve()
        if file.is_file() and file.is_relative_to(root):
            return file
    return None


def create_app() -> FastAPI:
    state.price_cache = PriceCache()
    app = FastAPI(title="FinAlly", lifespan=lifespan)

    @app.exception_handler(InvalidInputError)
    async def invalid_input(_: Request, exc: InvalidInputError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(TradeError)
    async def trade_error(_: Request, exc: TradeError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok"}

    app.include_router(create_stream_router(state.price_cache))
    app.include_router(portfolio.router)
    app.include_router(watchlist.router)
    app.include_router(chat.router)

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        file = _static_file(path) or _static_file("")
        if file is None:
            raise HTTPException(404, "Frontend not built")
        return FileResponse(file)

    return app


app = create_app()
