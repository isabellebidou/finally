import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import connect


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_unknown_api_is_404(client):
    assert client.get("/api/nope").status_code == 404


def test_no_static_dir_does_not_fail(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path / "missing")
    assert client.get("/").status_code == 404


def test_static_and_spa_fallback(client, monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("INDEX")
    (tmp_path / "about.html").write_text("ABOUT")
    (tmp_path / "_next").mkdir()
    (tmp_path / "_next" / "app.js").write_text("JS")
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    assert client.get("/").text == "INDEX"
    assert client.get("/about").text == "ABOUT"
    assert client.get("/_next/app.js").text == "JS"
    assert client.get("/some/route").text == "INDEX"
    assert client.get("/../../etc/passwd").text == "INDEX"


def test_lifespan_tracks_watchlist_and_positions(db_env):
    from app import state
    from app.db import init_db, now_iso

    init_db()
    with connect() as conn:
        conn.execute("DELETE FROM watchlist")
        conn.execute("INSERT INTO watchlist VALUES ('AAPL', ?)", (now_iso(),))
        conn.execute("INSERT INTO positions VALUES ('TSLA', 1, 100, ?)", (now_iso(),))
    with TestClient(main.create_app()):
        assert sorted(state.market.get_tickers()) == ["AAPL", "TSLA"]
    assert state.market is None


def test_sse_stream_route_registered(client):
    paths = {r.path for r in client.app.routes}
    assert "/api/stream/prices" in paths
    assert "/api/portfolio/trade" in paths


@pytest.mark.asyncio
async def test_snapshot_loop_records(db_env):
    from app.db import init_db

    init_db()
    task = asyncio.create_task(main._snapshot_loop(0.01))
    await asyncio.sleep(0.05)
    task.cancel()
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM portfolio_snapshots").fetchone()[0] >= 2
