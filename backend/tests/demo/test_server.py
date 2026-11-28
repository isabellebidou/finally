"""Tests for the browser demo server (demo/server.py)."""

import os
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.market.simulator import SimulatorDataSource
from demo.server import DEFAULT_TICKERS, create_app


@pytest.fixture
def client():
    # Fast simulator so prices exist immediately; never hit the network
    app = create_app(lambda cache: SimulatorDataSource(cache, update_interval=0.05))
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_index_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    assert "/api/stream/prices" in res.text


def test_info_reports_simulator(client):
    assert client.get("/api/demo/info").json() == {
        "source": "simulator",
        "tickers": len(DEFAULT_TICKERS),
    }


def test_watchlist_has_defaults_with_prices(client):
    rows = client.get("/api/watchlist").json()
    assert [r["ticker"] for r in rows] == DEFAULT_TICKERS
    assert all(isinstance(r["price"], float) for r in rows)


def test_add_ticker_normalizes_and_prices(client):
    res = client.post("/api/watchlist", json={"ticker": " pypl "})
    assert res.status_code == 200
    body = res.json()
    assert body["ticker"] == "PYPL"
    assert body["price"] is not None
    assert "PYPL" in [r["ticker"] for r in client.get("/api/watchlist").json()]


def test_add_is_idempotent(client):
    client.post("/api/watchlist", json={"ticker": "PYPL"})
    client.post("/api/watchlist", json={"ticker": "PYPL"})
    tickers = [r["ticker"] for r in client.get("/api/watchlist").json()]
    assert tickers.count("PYPL") == 1


@pytest.mark.parametrize("bad", ["", "TOOLONG", "AB1", "A-B"])
def test_add_invalid_ticker_is_422(client, bad):
    assert client.post("/api/watchlist", json={"ticker": bad}).status_code == 422


def test_add_missing_body_is_422(client):
    assert client.post("/api/watchlist", json={}).status_code == 422


def test_remove_ticker(client):
    assert client.delete("/api/watchlist/aapl").status_code == 204
    tickers = [r["ticker"] for r in client.get("/api/watchlist").json()]
    assert "AAPL" not in tickers
    assert "AAPL" not in client.app.state.prices


def test_remove_absent_is_idempotent(client):
    assert client.delete("/api/watchlist/ZZZZ").status_code == 204


def test_remove_invalid_is_422(client):
    assert client.delete("/api/watchlist/123").status_code == 422


def test_default_factory_picks_simulator_without_key():
    with patch.dict(os.environ, {}, clear=True):
        with TestClient(create_app()) as c:
            assert c.get("/api/demo/info").json()["source"] == "simulator"
