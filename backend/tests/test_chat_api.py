"""Chat persistence, mock responses and action execution regression coverage."""

from fastapi.testclient import TestClient

from app.main import create_app
from app.market import PriceCache


def _client(db_path, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    cache = PriceCache()
    cache.update("AAPL", 100)
    return TestClient(create_app(db_path=db_path, price_cache=cache))


def test_chat_mock_buy_executes_and_persists_conversation(tmp_path, monkeypatch):
    with _client(tmp_path / "finally.db", monkeypatch) as client:
        client.app.state.price_cache.update("AAPL", 100)
        response = client.post("/api/chat", json={"message": "buy one share"})
        assert response.status_code == 200
        body = response.json()
        assert body["actions"] == [{
            "type": "trade", "ticker": "AAPL", "side": "buy", "quantity": 1,
            "price": 100.0, "status": "ok", "error": None, "action": None,
        }]
        portfolio = client.get("/api/portfolio").json()
        assert portfolio["cash_balance"] == 9900
        assert portfolio["positions"][0]["quantity"] == 1
        history = client.get("/api/chat").json()
        assert [message["role"] for message in history] == ["user", "assistant"]
        assert history[0]["content"] == "buy one share"
        assert history[1]["actions"] == body["actions"]


def test_chat_mock_watchlist_change_and_validation_failure_are_reported(tmp_path, monkeypatch):
    with _client(tmp_path / "finally.db", monkeypatch) as client:
        added = client.post("/api/chat", json={"message": "add a ticker"}).json()
        assert added["actions"][0]["status"] == "ok"
        assert any(item["ticker"] == "PYPL" for item in client.get("/api/watchlist").json())

        failed = client.post("/api/chat", json={"message": "sell a share"}).json()
        assert failed["actions"][0]["status"] == "error"
        assert failed["actions"][0]["error"] == "Insufficient shares"


def test_chat_without_key_returns_friendly_message_and_stores_history(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_MOCK", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with TestClient(create_app(db_path=tmp_path / "finally.db")) as client:
        assert client.get("/api/chat/status").json() == {"configured": False, "mode": "unavailable"}
        response = client.post("/api/chat", json={"message": "Summarize my portfolio"})
        assert response.status_code == 200
        assert "OpenRouter API key" in response.json()["message"]
        assert response.json()["actions"] == []


def test_chat_rejects_empty_or_extra_fields(tmp_path, monkeypatch):
    with _client(tmp_path / "finally.db", monkeypatch) as client:
        assert client.post("/api/chat", json={"message": "  "}).status_code == 422
        assert client.post("/api/chat", json={"message": "hello", "extra": True}).status_code == 422
        assert client.get("/api/chat/status").json() == {"configured": True, "mode": "mock"}
