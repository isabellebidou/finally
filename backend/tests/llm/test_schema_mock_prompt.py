import json

import pytest

from app.llm import client
from app.llm.client import get_llm_response, parse_response
from app.llm.mock import mock_response
from app.llm.prompt import build_messages

PORTFOLIO = {
    "cash_balance": 9000.0,
    "total_value": 10100.0,
    "unrealized_pnl": 100.0,
    "positions": [
        {"ticker": "AAPL", "quantity": 5, "avg_cost": 180.0, "current_price": 200.0,
         "market_value": 1000.0, "unrealized_pnl": 100.0, "pnl_percent": 11.11},
    ],
}


def test_parse_full_response():
    raw = json.dumps({
        "message": "ok",
        "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 2.5}],
        "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
    })
    r = parse_response(raw)
    assert r.trades[0].quantity == 2.5
    assert r.watchlist_changes[0].action == "add"


def test_parse_message_only():
    r = parse_response('{"message": "hi"}')
    assert r.message == "hi" and r.trades == [] and r.watchlist_changes == []


@pytest.mark.parametrize("raw", [
    None, "", "not json", '{"trades": []}',
    '{"message": "x", "trades": [{"ticker": "AAPL", "side": "hold", "quantity": 1}]}',
    '{"message": "x", "watchlist_changes": [{"ticker": "AAPL", "action": "delete"}]}',
])
def test_parse_malformed_returns_none(raw):
    assert parse_response(raw) is None


@pytest.mark.parametrize("msg,trade,change", [
    ("Please BUY something", ("AAPL", "buy"), None),
    ("sell it", ("AAPL", "sell"), None),
    ("add pypl", None, ("PYPL", "add")),
    ("remove pypl", None, ("PYPL", "remove")),
    ("buy and sell", ("AAPL", "buy"), None),
])
def test_mock_table(msg, trade, change):
    r = mock_response(msg)
    if trade:
        assert (r.trades[0].ticker, r.trades[0].side, r.trades[0].quantity) == (*trade, 1)
    else:
        assert r.trades == []
    if change:
        assert (r.watchlist_changes[0].ticker, r.watchlist_changes[0].action) == change
    else:
        assert r.watchlist_changes == []


def test_mock_default_message_only():
    r = mock_response("hello")
    assert r.message and r.trades == [] and r.watchlist_changes == []


def test_build_messages_includes_context_and_history():
    history = [
        {"role": "user", "content": "buy", "actions": None},
        {"role": "assistant", "content": "done", "actions": [{"type": "trade", "status": "ok"}]},
    ]
    msgs = build_messages(PORTFOLIO, [{"ticker": "AAPL", "price": 200.0}, {"ticker": "ZZZ", "price": None}],
                          history, "how am I doing?")
    assert msgs[0]["role"] == "system" and "FinAlly" in msgs[0]["content"]
    ctx = msgs[1]["content"]
    assert "9,000.00" in ctx and "AAPL" in ctx and "ZZZ --" in ctx
    assert msgs[2] == {"role": "user", "content": "buy"}
    assert "Action results" in msgs[3]["content"] and '"status": "ok"' in msgs[3]["content"]
    assert msgs[-1] == {"role": "user", "content": "how am I doing?"}


async def test_mock_mode_skips_api(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.setattr(client, "_call_sync", lambda m: pytest.fail("API called"))
    r = await get_llm_response([], "buy")
    assert r.trades[0].side == "buy"


async def test_missing_key_fallback(monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(client, "_call_sync", lambda m: pytest.fail("API called"))
    r = await get_llm_response([], "buy")
    assert r.message == client.FALLBACK_NO_KEY and r.trades == []


@pytest.mark.parametrize("name,key", [
    ("OPENROUTER_API_KEY", "your-openrouter-api-key-here"),
    ("OPENROUTER_API_KEY", "  "),
    ("OPENAI_API_KEY", "your-openai-api-key-here"),
])
async def test_placeholder_key_treated_as_missing(monkeypatch, name, key):
    monkeypatch.setenv(name, key)
    monkeypatch.setattr(client, "_call_sync", lambda m: pytest.fail("API called"))
    r = await get_llm_response([], "hi")
    assert r.message == client.FALLBACK_NO_KEY and r.trades == []


async def test_invalid_output_fallback(monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(client, "_call_sync", lambda m: "garbage")
    r = await get_llm_response([], "hi")
    assert r.message == client.FALLBACK_ERROR and r.trades == []


async def test_exception_fallback(monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")

    def boom(m):
        raise RuntimeError("network")
    monkeypatch.setattr(client, "_call_sync", boom)
    r = await get_llm_response([], "hi")
    assert r.message == client.FALLBACK_ERROR


async def test_timeout_fallback(monkeypatch):
    import time
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(client, "TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(client, "_call_sync", lambda m: time.sleep(0.3) or '{"message": "late"}')
    r = await get_llm_response([], "hi")
    assert r.message == client.FALLBACK_TIMEOUT


async def test_valid_output(monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setattr(client, "_call_sync",
                        lambda m: '{"message": "ok", "trades": [{"ticker": "MSFT", "side": "sell", "quantity": 3}]}')
    r = await get_llm_response([], "hi")
    assert r.trades[0].ticker == "MSFT"
