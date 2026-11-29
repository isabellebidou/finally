"""Portfolio REST routes."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.portfolio import service

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


class TradeIn(BaseModel):
    ticker: str
    quantity: float = Field(gt=0)
    side: Literal["buy", "sell"]


@router.get("")
async def get_portfolio() -> dict:
    return service.get_portfolio()


@router.post("/trade")
async def trade(body: TradeIn) -> dict:
    return await service.execute_trade(body.ticker, body.side, body.quantity)


@router.get("/history")
async def history() -> list[dict]:
    return service.get_history()
