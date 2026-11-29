import pytest

from app.llm import service
from app.llm.schema import LLMResponse

ACTION_KEYS = {"type", "ticker", "status", "error", "side", "quantity", "price", "action"}


@pytest.fixture
def mock_client(client, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    return client


def test_empty_history(mock_client):
    assert mock_client.get("/api/chat").json() == []


def test_buy_executes_trade_and_persists(mock_client):
    r = mock_client.post("/api/chat", json={"message": "Buy some apple"})
    assert r.status_code == 200
    body = r.json()
    assert body["message"]
    [action] = body["actions"]
    assert set(action) == ACTION_KEYS
    assert action | {"price": None} == {
        "type": "trade", "ticker": "AAPL", "status": "ok", "error": None, "side": "buy",
        "quantity": 1.0, "price": None, "action": None,
    }
    assert action["price"] > 0

    positions = mock_client.get("/api/portfolio").json()["positions"]
    assert [p["ticker"] for p in positions] == ["AAPL"]

    history = mock_client.get("/api/chat").json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["actions"] is None and history[0]["content"] == "Buy some apple"
    assert history[1]["actions"] == body["actions"]
    assert set(history[1]) == {"id", "role", "content", "actions", "created_at"}


def test_sell_without_shares_reports_error(mock_client):
    [action] = mock_client.post("/api/chat", json={"message": "sell"}).json()["actions"]
    assert action["status"] == "error" and "Insufficient shares" in action["error"]
    assert action["price"] is None


def test_add_and_remove_watchlist(mock_client):
    [a] = mock_client.post("/api/chat", json={"message": "add PYPL"}).json()["actions"]
    assert a["type"] == "watchlist" and a["action"] == "add" and a["status"] == "ok"
    assert "PYPL" in [w["ticker"] for w in mock_client.get("/api/watchlist").json()]

    [a] = mock_client.post("/api/chat", json={"message": "remove PYPL"}).json()["actions"]
    assert a["action"] == "remove" and a["status"] == "ok"
    assert "PYPL" not in [w["ticker"] for w in mock_client.get("/api/watchlist").json()]


def test_plain_message_no_actions(mock_client):
    assert mock_client.post("/api/chat", json={"message": "hello"}).json()["actions"] == []


def test_empty_message_is_422(mock_client):
    assert mock_client.post("/api/chat", json={"message": ""}).status_code == 422
    assert mock_client.post("/api/chat", json={}).status_code == 422


def test_missing_key_returns_200_friendly(client, monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    r = client.post("/api/chat", json={"message": "buy"})
    assert r.status_code == 200 and r.json()["actions"] == [] and r.json()["message"]


def test_llm_actions_mixed_failures_and_history_context(client, monkeypatch):
    seen = {}

    async def fake_llm(messages, user_message):
        seen["messages"] = messages
        return LLMResponse.model_validate({
            "message": "Doing it",
            "watchlist_changes": [{"ticker": "bad ticker!", "action": "add"},
                                  {"ticker": "PYPL", "action": "add"}],
            "trades": [{"ticker": "MSFT", "side": "buy", "quantity": 1000000},
                       {"ticker": "MSFT", "side": "buy", "quantity": 1}],
        })

    monkeypatch.setattr(service, "get_llm_response", fake_llm)
    client.post("/api/chat", json={"message": "first"})
    actions = client.post("/api/chat", json={"message": "second"}).json()["actions"]
    assert [a["status"] for a in actions] == ["error", "ok", "error", "ok"]
    assert "Invalid ticker" in actions[0]["error"]
    assert "Insufficient cash" in actions[2]["error"]

    msgs = seen["messages"]
    assert "Cash:" in msgs[1]["content"] and "PYPL" in msgs[1]["content"]
    assert msgs[2] == {"role": "user", "content": "first"}
    assert msgs[3]["role"] == "assistant" and "Action results" in msgs[3]["content"]
    assert msgs[-1] == {"role": "user", "content": "second"}


def test_history_limit(client, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    for i in range(30):
        client.post("/api/chat", json={"message": f"hi {i}"})
    assert len(client.get("/api/chat").json()) == 50

    seen = {}

    async def fake_llm(messages, user_message):
        seen["n"] = len(messages)
        return LLMResponse(message="ok")

    monkeypatch.setattr(service, "get_llm_response", fake_llm)
    client.post("/api/chat", json={"message": "last"})
    assert seen["n"] == 2 + 20 + 1
