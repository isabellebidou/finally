import sqlite3

from app.db import DEFAULT_TICKERS, connect, db_path, init_db


def test_db_path_default(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    path = db_path()
    assert path.name == "finally.db"
    assert path.parent.name == "db"
    assert (path.parent.parent / "backend").is_dir()


def test_init_creates_and_seeds(db_env):
    init_db()
    with connect() as conn:
        assert conn.execute("SELECT cash_balance FROM users_profile").fetchall()[0][0] == 10000.0
        tickers = {r[0] for r in conn.execute("SELECT ticker FROM watchlist")}
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tickers == set(DEFAULT_TICKERS)
    assert {"positions", "trades", "portfolio_snapshots", "chat_messages"} <= tables


def test_init_is_idempotent_and_keeps_data(db_env):
    init_db()
    with connect() as conn:
        conn.execute("UPDATE users_profile SET cash_balance = 5")
        conn.execute("DELETE FROM watchlist WHERE ticker = 'AAPL'")
    init_db()
    with connect() as conn:
        assert conn.execute("SELECT cash_balance FROM users_profile").fetchone()[0] == 5
        assert conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] == 9


def test_init_creates_parent_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "nested" / "x.db"))
    init_db()
    assert (tmp_path / "nested" / "x.db").is_file()


def test_connect_rolls_back_on_error(db_env):
    init_db()
    try:
        with connect() as conn:
            conn.execute("UPDATE users_profile SET cash_balance = 1")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    with connect() as conn:
        assert conn.execute("SELECT cash_balance FROM users_profile").fetchone()[0] == 10000.0
        assert isinstance(conn, sqlite3.Connection)
