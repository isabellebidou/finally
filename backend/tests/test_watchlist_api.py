from fastapi.testclient import TestClient

from app.main import create_app


def test_watchlist_add_remove_and_validation(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "finally.db")) as client:
        initial = client.get("/api/watchlist")
        assert initial.status_code == 200
        assert len(initial.json()) == 10

        added = client.post("/api/watchlist", json={"ticker": " pltr "})
        assert added.status_code == 200
        assert added.json()["ticker"] == "PLTR"
        assert any(item["ticker"] == "PLTR" for item in client.get("/api/watchlist").json())

        duplicate = client.post("/api/watchlist", json={"ticker": "PLTR"})
        assert duplicate.status_code == 200
        assert len([item for item in client.get("/api/watchlist").json() if item["ticker"] == "PLTR"]) == 1

        invalid = client.post("/api/watchlist", json={"ticker": "BRK.B"})
        assert invalid.status_code == 422
        removed = client.delete("/api/watchlist/PLTR")
        assert removed.status_code == 204
        assert not any(item["ticker"] == "PLTR" for item in client.get("/api/watchlist").json())


def test_held_ticker_remains_tracked_until_position_is_closed(tmp_path):
    with TestClient(create_app(db_path=tmp_path / "finally.db")) as client:
        added = client.post("/api/watchlist", json={"ticker": "PLTR"})
        assert added.status_code == 200
        client.app.state.price_cache.update("PLTR", 50)

        bought = client.post(
            "/api/portfolio/trade", json={"ticker": "PLTR", "quantity": 2, "side": "buy"}
        )
        assert bought.status_code == 200
        assert "PLTR" in client.app.state.market_data_source.get_tickers()

        assert client.delete("/api/watchlist/PLTR").status_code == 204
        assert "PLTR" in client.app.state.market_data_source.get_tickers()

        sold = client.post(
            "/api/portfolio/trade", json={"ticker": "PLTR", "quantity": 2, "side": "sell"}
        )
        assert sold.status_code == 200
        assert "PLTR" not in client.app.state.market_data_source.get_tickers()

