from app import state
from app.db import DEFAULT_TICKERS


def test_list_default_watchlist_with_prices(client):
    body = client.get("/api/watchlist").json()
    assert [r["ticker"] for r in body] == DEFAULT_TICKERS
    assert all(isinstance(r["price"], float) for r in body)


def test_add_ticker_normalizes_and_tracks(client):
    r = client.post("/api/watchlist", json={"ticker": " pypl "})
    assert r.status_code == 200
    assert r.json()["ticker"] == "PYPL"
    assert r.json()["price"] is not None
    assert "PYPL" in state.market.get_tickers()
    assert "PYPL" in [t["ticker"] for t in client.get("/api/watchlist").json()]


def test_add_is_idempotent(client):
    client.post("/api/watchlist", json={"ticker": "AAPL"})
    tickers = [t["ticker"] for t in client.get("/api/watchlist").json()]
    assert tickers.count("AAPL") == 1


def test_add_invalid_ticker_is_422(client):
    for bad in ["", "TOOLONG", "AB1", "A-B"]:
        r = client.post("/api/watchlist", json={"ticker": bad})
        assert r.status_code == 422, bad
        assert "detail" in r.json()
    assert client.post("/api/watchlist", json={}).status_code == 422


def test_remove_untracks(client):
    assert client.delete("/api/watchlist/aapl").status_code == 204
    assert "AAPL" not in [t["ticker"] for t in client.get("/api/watchlist").json()]
    assert "AAPL" not in state.market.get_tickers()
    assert state.price_cache.get_price("AAPL") is None


def test_remove_is_idempotent(client):
    assert client.delete("/api/watchlist/ZZZ").status_code == 204
    assert client.delete("/api/watchlist/ZZZ").status_code == 204


def test_remove_invalid_is_422(client):
    assert client.delete("/api/watchlist/AB12").status_code == 422


def test_remove_held_ticker_keeps_tracking(client):
    client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "buy"})
    client.delete("/api/watchlist/AAPL")
    assert "AAPL" in state.market.get_tickers()
    assert state.price_cache.get_price("AAPL") is not None
    # Selling the whole position then stops tracking
    client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "sell"})
    assert "AAPL" not in state.market.get_tickers()
