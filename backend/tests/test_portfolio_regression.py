"""Regression coverage for persistent portfolio behavior through the HTTP API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app
from app.market import PriceCache
from app.portfolio import record_portfolio_snapshot


def _client(db_path, prices: dict[str, float] | None = None) -> TestClient:
    cache = PriceCache()
    for ticker, price in (prices or {}).items():
        cache.update(ticker, price)
    return TestClient(create_app(db_path=db_path, price_cache=cache))


def _set_prices(client: TestClient, prices: dict[str, float]) -> None:
    # App lifespan seeds the simulator cache, so set deterministic fixtures after startup.
    for ticker, price in prices.items():
        client.app.state.price_cache.update(ticker, price)


def test_buy_sell_and_weighted_average_cost_persist_across_app_restart(tmp_path):
    db_path = tmp_path / "finally.db"
    with _client(db_path, {"AAPL": 100}) as client:
        _set_prices(client, {"AAPL": 100})
        first = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 2, "side": "buy"})
        assert first.status_code == 200
        assert first.json()["portfolio"]["cash_balance"] == 9800

        # A second fill at a changed market price updates weighted average cost.
        client.app.state.price_cache.update("AAPL", 110)
        second = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 2, "side": "buy"})
        assert second.status_code == 200
        position = second.json()["portfolio"]["positions"][0]
        assert position["quantity"] == 4
        assert position["avg_cost"] == 105

        sold = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "sell"})
        assert sold.status_code == 200
        assert sold.json()["portfolio"]["positions"][0]["quantity"] == 3
        assert sold.json()["portfolio"]["positions"][0]["avg_cost"] == 105

    # A new app instance using the same SQLite file sees the saved cash and shares.
    with _client(db_path, {"AAPL": 120}) as restarted:
        _set_prices(restarted, {"AAPL": 120})
        portfolio = restarted.get("/api/portfolio").json()
        position = portfolio["positions"][0]
        assert portfolio["cash_balance"] == 9690
        assert position["quantity"] == 3
        assert position["avg_cost"] == 105
        assert position["current_price"] == 120
        assert position["unrealized_pnl"] == 45


def test_rejected_trades_leave_cash_positions_trades_and_history_unchanged(tmp_path):
    with _client(tmp_path / "finally.db", {"AAPL": 100}) as client:
        _set_prices(client, {"AAPL": 100})
        before_portfolio = client.get("/api/portfolio").json()
        before_history = client.get("/api/portfolio/history").json()

        too_expensive = client.post(
            "/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 101, "side": "buy"}
        )
        assert too_expensive.status_code == 400
        cannot_sell = client.post(
            "/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "sell"}
        )
        assert cannot_sell.status_code == 400

        assert client.get("/api/portfolio").json() == before_portfolio
        assert client.get("/api/portfolio/history").json() == before_history
        with client.app.state.database.connection() as connection:
            assert connection.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0


def test_trade_records_immediate_snapshot_and_history_is_oldest_first(tmp_path):
    with _client(tmp_path / "finally.db", {"MSFT": 50}) as client:
        _set_prices(client, {"MSFT": 50})
        response = client.post(
            "/api/portfolio/trade", json={"ticker": "MSFT", "quantity": 2.5, "side": "buy"}
        )
        assert response.status_code == 200
        trade = response.json()["trade"]
        assert trade["ticker"] == "MSFT"
        assert trade["quantity"] == 2.5
        assert trade["price"] == 50

        history = client.get("/api/portfolio/history").json()
        assert len(history) >= 1  # every successful trade records an immediate snapshot
        assert history[-1]["total_value"] == 10000
        assert all(
            history[index]["recorded_at"] <= history[index + 1]["recorded_at"]
            for index in range(len(history) - 1)
        )


def test_invalid_trade_input_is_rejected_without_side_effects(tmp_path):
    with _client(tmp_path / "finally.db", {"AAPL": 100}) as client:
        _set_prices(client, {"AAPL": 100})
        cases = [
            {"ticker": "TOOLONG", "quantity": 1, "side": "buy"},
            {"ticker": "AAPL", "quantity": 0, "side": "buy"},
            {"ticker": "AAPL", "quantity": -1, "side": "buy"},
            {"ticker": "AAPL", "quantity": 1, "side": "hold"},
        ]
        for payload in cases:
            response = client.post("/api/portfolio/trade", json=payload)
            assert response.status_code == 422, payload

        non_finite = client.post(
            "/api/portfolio/trade",
            content='{"ticker":"AAPL","quantity":1e999,"side":"buy"}',
            headers={"content-type": "application/json"},
        )
        assert non_finite.status_code == 422

        assert client.get("/api/portfolio").json()["cash_balance"] == 10000
        with client.app.state.database.connection() as connection:
            assert connection.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0


def test_portfolio_uses_average_cost_when_current_price_is_missing(tmp_path):
    db_path = tmp_path / "finally.db"
    with _client(db_path, {"NVDA": 80}) as client:
        _set_prices(client, {"NVDA": 80})
        bought = client.post(
            "/api/portfolio/trade", json={"ticker": "NVDA", "quantity": 2, "side": "buy"}
        )
        assert bought.status_code == 200

    with _client(db_path) as restarted:
        restarted.app.state.price_cache.remove("NVDA")
        portfolio = restarted.get("/api/portfolio").json()
        position = portfolio["positions"][0]
        assert position["current_price"] == position["avg_cost"] == 80
        assert position["unrealized_pnl"] == 0


def test_periodic_snapshot_helper_records_current_portfolio_value(tmp_path):
    with _client(tmp_path / "finally.db") as client:
        record_portfolio_snapshot(
            client.app.state.database, client.app.state.price_cache
        )

        history = client.get("/api/portfolio/history").json()
        assert len(history) == 1
        assert history[-1]["total_value"] == 10000
