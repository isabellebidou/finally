"""Watchlist REST routes."""

from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.watchlist import service

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class TickerIn(BaseModel):
    ticker: str


@router.get("")
async def list_watchlist() -> list[dict]:
    return service.list_watchlist()


@router.post("")
async def add(body: TickerIn) -> dict:
    return await service.add_to_watchlist(body.ticker)


@router.delete("/{ticker}", status_code=204)
async def remove(ticker: str) -> Response:
    await service.remove_from_watchlist(ticker)
    return Response(status_code=204)
