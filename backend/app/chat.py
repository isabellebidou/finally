"""Persistent chat API and assistant actions for the paper-trading portfolio."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.portfolio import TradeRequest, execute_trade_order
from app.watchlist import WatchlistRequest

CHAT_TIMEOUT_SECONDS = 30
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "trades": {"type": "array", "items": {"type": "object", "properties": {
            "ticker": {"type": "string"}, "side": {"type": "string", "enum": ["buy", "sell"]},
            "quantity": {"type": "number"}}, "required": ["ticker", "side", "quantity"], "additionalProperties": False}},
        "watchlist_changes": {"type": "array", "items": {"type": "object", "properties": {
            "ticker": {"type": "string"}, "action": {"type": "string", "enum": ["add", "remove"]}},
            "required": ["ticker", "action"], "additionalProperties": False}},
    },
    "required": ["message", "trades", "watchlist_changes"],
    "additionalProperties": False,
}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=4000)

    @field_validator("message")
    @classmethod
    def strip_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message cannot be blank")
        return value


def _mock_response(message: str) -> dict[str, Any]:
    lowered = message.lower()
    if "buy" in lowered:
        return {"message": "I’ll place a paper order to buy 1 share of AAPL.", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1}], "watchlist_changes": []}
    if "sell" in lowered:
        return {"message": "I’ll place a paper order to sell 1 share of AAPL.", "trades": [{"ticker": "AAPL", "side": "sell", "quantity": 1}], "watchlist_changes": []}
    if "add" in lowered:
        return {"message": "I’ll add PYPL to your watchlist.", "trades": [], "watchlist_changes": [{"ticker": "PYPL", "action": "add"}]}
    if "remove" in lowered:
        return {"message": "I’ll remove PYPL from your watchlist.", "trades": [], "watchlist_changes": [{"ticker": "PYPL", "action": "remove"}]}
    return {"message": "I can review your portfolio, explain its current positions, and help manage your paper trades and watchlist.", "trades": [], "watchlist_changes": []}


def _portfolio_context(request: Request) -> dict[str, Any]:
    database = request.app.state.database
    with database.connection() as connection:
        profile = connection.execute("SELECT cash_balance FROM users_profile WHERE id = 1").fetchone()
        positions = connection.execute("SELECT ticker, quantity, avg_cost FROM positions ORDER BY ticker").fetchall()
        watched = connection.execute("SELECT ticker FROM watchlist ORDER BY ticker").fetchall()
    cache = request.app.state.price_cache
    holdings = []
    total_market_value = 0.0
    for row in positions:
        ticker, quantity, avg_cost = str(row[0]), float(row[1]), float(row[2])
        price = float(cache.get_price(ticker) or avg_cost)
        value = quantity * price
        total_market_value += value
        holdings.append({"ticker": ticker, "quantity": quantity, "avg_cost": avg_cost,
                         "current_price": price, "unrealized_pnl": value - quantity * avg_cost})
    cash = float(profile[0]) if profile else 0.0
    watchlist = [{"ticker": row[0], "price": cache.get_price(row[0])} for row in watched]
    return {"cash_balance": cash, "total_value": cash + total_market_value,
            "positions": holdings, "watchlist": watchlist}


def _call_llm(messages: list[dict[str, str]], api_key: str) -> dict[str, Any]:
    from litellm import completion

    response = completion(
        model="openrouter/openai/gpt-oss-120b",
        api_base="https://openrouter.ai/api/v1",
        api_key=api_key,
        messages=messages,
        timeout=CHAT_TIMEOUT_SECONDS,
        response_format={"type": "json_schema", "json_schema": {
            "name": "finally_chat_response", "strict": True, "schema": RESPONSE_SCHEMA}},
        extra_body={"provider": {"order": ["Cerebras"], "allow_fallbacks": True}},
    )
    content = response.choices[0].message.content
    parsed = json.loads(content or "")
    if not isinstance(parsed, dict) or not isinstance(parsed.get("message"), str):
        raise ValueError("invalid chat response")
    parsed.setdefault("trades", [])
    parsed.setdefault("watchlist_changes", [])
    return parsed


def create_chat_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/chat/status")
    def get_chat_status() -> dict[str, Any]:
        mock = os.getenv("LLM_MOCK", "").lower() == "true"
        configured = mock or bool(os.getenv("OPENROUTER_API_KEY"))
        return {"configured": configured, "mode": "mock" if mock else "openrouter" if configured else "unavailable"}

    @router.get("/api/chat")
    def get_chat(request: Request) -> list[dict[str, Any]]:
        with request.app.state.database.connection() as connection:
            rows = connection.execute(
                "SELECT id, role, content, actions, created_at FROM "
                "(SELECT id, role, content, actions, created_at FROM chat_messages "
                "ORDER BY id DESC LIMIT 50) ORDER BY id ASC"
            ).fetchall()
        return [{"id": row[0], "role": row[1], "content": row[2],
                 "actions": json.loads(row[3]) if row[3] else None, "created_at": row[4]} for row in rows]

    @router.post("/api/chat")
    async def post_chat(body: ChatRequest, request: Request) -> dict[str, Any]:
        database = request.app.state.database
        with database.connection() as connection:
            history = connection.execute(
                "SELECT role, content, actions FROM (SELECT id, role, content, actions "
                "FROM chat_messages ORDER BY id DESC LIMIT 20) ORDER BY id ASC"
            ).fetchall()
        prompt = [{"role": "system", "content": (
            "You are FinAlly, a concise, data-driven paper trading assistant. "
            "Analyze the portfolio and watchlist context. Only include trades or watchlist changes "
            "when the user explicitly requests them or clearly agrees. All trades use simulated funds. "
            "Respond with the required JSON schema. Current context: "
            + json.dumps(_portfolio_context(request), separators=(",", ":"))
        )}]
        for row in history:
            content = str(row[1])
            if row[2]:
                content += "\nAction results: " + str(row[2])
            prompt.append({"role": str(row[0]), "content": content})
        prompt.append({"role": "user", "content": body.message})

        response: dict[str, Any]
        if os.getenv("LLM_MOCK", "").lower() == "true":
            response = _mock_response(body.message)
        elif not os.getenv("OPENROUTER_API_KEY"):
            response = {"message": "Chat is not configured yet. Add an OpenRouter API key to enable the assistant.", "trades": [], "watchlist_changes": []}
        else:
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(_call_llm, prompt, os.environ["OPENROUTER_API_KEY"]),
                    timeout=CHAT_TIMEOUT_SECONDS,
                )
            except Exception:
                response = {"message": "I couldn’t reach the assistant just now. Please try again.", "trades": [], "watchlist_changes": []}

        actions: list[dict[str, Any]] = []
        source = request.app.state.market_data_source
        for change in response.get("watchlist_changes", []):
            try:
                item = WatchlistRequest(ticker=change["ticker"])
                if change["action"] not in {"add", "remove"}:
                    raise ValueError("action must be add or remove")
                if change["action"] == "add":
                    with database.connection(immediate=True) as connection:
                        connection.execute("INSERT OR IGNORE INTO watchlist (ticker, added_at) VALUES (?, ?)", (item.ticker, datetime.now(timezone.utc).isoformat()))
                    if item.ticker not in source.get_tickers():
                        await source.add_ticker(item.ticker)
                else:
                    with database.connection(immediate=True) as connection:
                        connection.execute("DELETE FROM watchlist WHERE ticker = ?", (item.ticker,))
                        held = connection.execute("SELECT 1 FROM positions WHERE ticker = ?", (item.ticker,)).fetchone() is not None
                    if not held and item.ticker in source.get_tickers():
                        await source.remove_ticker(item.ticker)
                actions.append({"type": "watchlist", "ticker": item.ticker, "action": change["action"], "status": "ok", "error": None, "side": None, "quantity": None, "price": None})
            except Exception as error:
                actions.append({"type": "watchlist", "ticker": str(change.get("ticker", "")), "action": change.get("action"), "status": "error", "error": str(error), "side": None, "quantity": None, "price": None})
        for trade in response.get("trades", []):
            try:
                order = TradeRequest(ticker=trade["ticker"], side=trade["side"], quantity=trade["quantity"])
                result = await execute_trade_order(database, request.app.state.price_cache, source, order)
                actions.append({"type": "trade", "ticker": order.ticker, "side": order.side, "quantity": order.quantity, "price": result["trade"]["price"], "status": "ok", "error": None, "action": None})
            except Exception as error:
                actions.append({"type": "trade", "ticker": str(trade.get("ticker", "")), "side": trade.get("side"), "quantity": trade.get("quantity"), "price": None, "status": "error", "error": getattr(error, "detail", str(error)), "action": None})

        created_at = datetime.now(timezone.utc).isoformat()
        with database.connection(immediate=True) as connection:
            connection.execute("INSERT INTO chat_messages (role, content, actions, created_at) VALUES ('user', ?, NULL, ?)", (body.message, created_at))
            connection.execute("INSERT INTO chat_messages (role, content, actions, created_at) VALUES ('assistant', ?, ?, ?)", (response["message"], json.dumps(actions), created_at))
        return {"message": response["message"], "actions": actions}

    return router
