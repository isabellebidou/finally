from fastapi import HTTPException

from app.llm.actions import execute_actions
from app.llm.schema import LLMResponse


class Recorder:
    def __init__(self):
        self.calls = []

    def add(self, ticker):
        self.calls.append(("add", ticker))
        if ticker == "BAD123":
            raise ValueError("Invalid ticker")

    async def remove(self, ticker):
        self.calls.append(("remove", ticker))

    def trade(self, ticker, side, quantity):
        self.calls.append(("trade", ticker, side, quantity))
        if side == "sell":
            raise HTTPException(400, "Insufficient shares")
        return {"id": 1, "ticker": ticker, "side": side, "quantity": quantity,
                "price": 190.5, "executed_at": "now"}


async def test_order_and_per_action_results():
    r = Recorder()
    resp = LLMResponse.model_validate({
        "message": "x",
        "trades": [{"ticker": "aapl", "side": "sell", "quantity": 1},
                   {"ticker": "AAPL", "side": "buy", "quantity": 2}],
        "watchlist_changes": [{"ticker": "BAD123", "action": "add"},
                              {"ticker": "PYPL", "action": "remove"}],
    })
    results = await execute_actions(resp, r.add, r.remove, r.trade)

    assert [c[0] for c in r.calls] == ["add", "remove", "trade", "trade"]
    assert results == [
        {"type": "watchlist", "ticker": "BAD123", "status": "error", "error": "Invalid ticker",
         "side": None, "quantity": None, "price": None, "action": "add"},
        {"type": "watchlist", "ticker": "PYPL", "status": "ok", "error": None,
         "side": None, "quantity": None, "price": None, "action": "remove"},
        {"type": "trade", "ticker": "AAPL", "status": "error", "error": "Insufficient shares",
         "side": "sell", "quantity": 1.0, "price": None, "action": None},
        {"type": "trade", "ticker": "AAPL", "status": "ok", "error": None,
         "side": "buy", "quantity": 2.0, "price": 190.5, "action": None},
    ]


async def test_no_actions():
    r = Recorder()
    assert await execute_actions(LLMResponse(message="hi"), r.add, r.remove, r.trade) == []
    assert r.calls == []
