import asyncio

import pytest

from app import state
from app.errors import TradeError
from app.portfolio import service


def trade(client, ticker, quantity, side):
    return client.post("/api/portfolio/trade", json={"ticker": ticker, "quantity": quantity, "side": side})


def fix_price(ticker, price):
    """Pin a cached price; the simulator may overwrite it, so set it just before use."""
    state.price_cache.update(ticker, price)


def test_initial_portfolio(client):
    body = client.get("/api/portfolio").json()
    assert body == {"cash_balance": 10000.0, "total_value": 10000.0, "unrealized_pnl": 0.0, "positions": []}


def test_buy_response_shape_and_cash(client):
    r = trade(client, "AAPL", 2, "buy")
    assert r.status_code == 200
    body = r.json()
    t = body["trade"]
    assert set(t) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert (t["ticker"], t["side"], t["quantity"]) == ("AAPL", "buy", 2)
    p = body["portfolio"]
    assert p["cash_balance"] == pytest.approx(10000 - 2 * t["price"], abs=0.01)
    [pos] = p["positions"]
    assert set(pos) == {
        "ticker", "quantity", "avg_cost", "current_price", "market_value", "unrealized_pnl", "pnl_percent"
    }
    assert pos["quantity"] == 2
    assert pos["avg_cost"] == pytest.approx(t["price"])


def test_weighted_avg_cost_and_pnl(db_env):
    from app.db import init_db

    init_db()
    state.price_cache = type(state.price_cache)()
    state.market = None

    async def run():
        fix_price("AAPL", 100)
        await service.execute_trade("AAPL", "buy", 1)
        fix_price("AAPL", 200)
        await service.execute_trade("AAPL", "buy", 3)
        fix_price("AAPL", 150)
        r = await service.execute_trade("AAPL", "sell", 2)
        return r["portfolio"]

    p = asyncio.run(run())
    [pos] = p["positions"]
    assert pos["avg_cost"] == 175  # (100 + 600) / 4, unchanged by the sell
    assert pos["quantity"] == 2
    assert pos["unrealized_pnl"] == -50  # 2 * (150 - 175)
    assert pos["pnl_percent"] == pytest.approx(-14.29)
    assert p["cash_balance"] == 10000 - 700 + 300
    assert p["total_value"] == 9600 + 300
    # Held ticker without a price is valued at avg_cost
    state.price_cache.remove("AAPL")
    p = service.get_portfolio()
    assert p["positions"][0]["current_price"] is None
    assert p["positions"][0]["unrealized_pnl"] == 0
    assert p["total_value"] == 9600 + 350


def test_insufficient_cash_is_400(client):
    r = trade(client, "AAPL", 1_000_000, "buy")
    assert r.status_code == 400
    assert "Insufficient cash" in r.json()["detail"]
    assert client.get("/api/portfolio").json()["cash_balance"] == 10000


def test_insufficient_shares_is_400(client):
    trade(client, "AAPL", 1, "buy")
    r = trade(client, "AAPL", 2, "sell")
    assert r.status_code == 400
    assert "Insufficient shares" in r.json()["detail"]
    assert trade(client, "MSFT", 1, "sell").status_code == 400


def test_no_price_is_400(client):
    r = trade(client, "ZZZZ", 1, "buy")  # not tracked, so no price
    assert r.status_code == 400
    assert "No price" in r.json()["detail"]


def test_invalid_input_is_422(client):
    assert trade(client, "AAPL", 0, "buy").status_code == 422
    assert trade(client, "AAPL", -1, "buy").status_code == 422
    assert trade(client, "AAPL", 1, "hold").status_code == 422
    assert trade(client, "AAPL1", 1, "buy").status_code == 422
    assert client.post("/api/portfolio/trade", json={"ticker": "AAPL"}).status_code == 422


def test_quantity_rounding_and_tolerance(client):
    r = trade(client, "AAPL", 1.1234567, "buy")
    assert r.json()["trade"]["quantity"] == 1.123457
    # Selling within 1e-6 of the holding closes the position
    r = trade(client, "AAPL", 1.1234575, "sell")
    assert r.status_code == 200
    assert r.json()["portfolio"]["positions"] == []
    # A tiny sub-1e-6 quantity rounds to 0 and is rejected
    assert trade(client, "AAPL", 1e-7, "buy").status_code == 422


def test_full_sell_removes_position(client):
    trade(client, "AAPL", 3, "buy")
    r = trade(client, "AAPL", 3, "sell")
    assert r.json()["portfolio"]["positions"] == []
    assert r.json()["portfolio"]["cash_balance"] == pytest.approx(10000, abs=200)


def test_history_has_startup_and_trade_snapshots(client):
    assert len(client.get("/api/portfolio/history").json()) == 1  # startup snapshot
    trade(client, "AAPL", 1, "buy")
    trade(client, "AAPL", 1, "sell")
    hist = client.get("/api/portfolio/history").json()
    assert len(hist) == 3
    assert set(hist[0]) == {"total_value", "recorded_at"}
    assert hist[0]["recorded_at"] <= hist[-1]["recorded_at"]


def test_history_limit_oldest_first(db_env):
    from app.db import connect, init_db

    init_db()
    with connect() as conn:
        conn.executemany(
            "INSERT INTO portfolio_snapshots (total_value, recorded_at) VALUES (?, ?)",
            [(float(i), f"t{i:04d}") for i in range(510)],
        )
    hist = service.get_history()
    assert len(hist) == 500
    assert hist[0]["total_value"] == 10.0
    assert hist[-1]["total_value"] == 509.0


def test_failed_trade_writes_nothing(db_env):
    from app.db import connect, init_db

    init_db()
    state.price_cache = type(state.price_cache)()
    state.market = None
    fix_price("AAPL", 100)
    with pytest.raises(TradeError):
        asyncio.run(service.execute_trade("AAPL", "buy", 101))
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM portfolio_snapshots").fetchone()[0] == 0


def test_concurrent_buys_cannot_double_spend(db_env):
    from app.db import init_db

    init_db()
    state.price_cache = type(state.price_cache)()
    state.market = None
    fix_price("AAPL", 100)

    async def run():
        return await asyncio.gather(
            *(service.execute_trade("AAPL", "buy", 30) for _ in range(5)), return_exceptions=True
        )

    results = asyncio.run(run())
    assert sum(isinstance(r, dict) for r in results) == 3
    assert sum(isinstance(r, TradeError) for r in results) == 2
    assert service.get_portfolio()["cash_balance"] == 1000
