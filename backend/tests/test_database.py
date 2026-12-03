from __future__ import annotations

import sqlite3

from app.database import DEFAULT_WATCHLIST, Database


def test_initialize_creates_schema_and_expected_seed_data(tmp_path):
    database = Database(tmp_path / "finally.db")
    database.initialize()

    with database.connection() as connection:
        profile = connection.execute(
            "SELECT id, cash_balance, created_at FROM users_profile"
        ).fetchone()
        tickers = [
            row["ticker"]
            for row in connection.execute("SELECT ticker FROM watchlist ORDER BY ticker")
        ]
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert profile["id"] == 1
    assert profile["cash_balance"] == 10000.0
    assert profile["created_at"].endswith("+00:00")
    assert tickers == sorted(DEFAULT_WATCHLIST)
    assert {
        "users_profile",
        "watchlist",
        "positions",
        "trades",
        "portfolio_snapshots",
        "chat_messages",
    } <= tables


def test_portfolio_data_persists_when_database_is_reopened(tmp_path):
    path = tmp_path / "persist.db"
    first_instance = Database(path)
    first_instance.initialize()
    with first_instance.connection() as connection:
        connection.execute("UPDATE users_profile SET cash_balance = 8123.45 WHERE id = 1")
        connection.execute(
            "INSERT INTO positions (ticker, quantity, avg_cost, updated_at) "
            "VALUES ('AAPL', 2.5, 187.25, '2026-01-02T03:04:05+00:00')"
        )

    reopened = Database(path)
    reopened.initialize()
    with reopened.connection() as connection:
        profile = connection.execute(
            "SELECT cash_balance FROM users_profile WHERE id = 1"
        ).fetchone()
        position = connection.execute(
            "SELECT quantity, avg_cost FROM positions WHERE ticker = 'AAPL'"
        ).fetchone()

    assert profile["cash_balance"] == 8123.45
    assert tuple(position) == (2.5, 187.25)


def test_initialize_is_idempotent_and_does_not_reset_user_state(tmp_path):
    database = Database(tmp_path / "idempotent.db")
    database.initialize()
    with database.connection() as connection:
        connection.execute("UPDATE users_profile SET cash_balance = 42 WHERE id = 1")
        connection.execute("DELETE FROM watchlist WHERE ticker = 'V'")
        connection.execute("INSERT INTO watchlist (ticker, added_at) VALUES ('PYPL', 'now')")

    database.initialize()
    with database.connection() as connection:
        cash = connection.execute("SELECT cash_balance FROM users_profile").fetchone()[0]
        tickers = {
            row[0] for row in connection.execute("SELECT ticker FROM watchlist")
        }

    assert cash == 42
    assert "PYPL" in tickers
    assert "V" not in tickers
    assert len(tickers) == len(DEFAULT_WATCHLIST)


def test_connection_rolls_back_on_error_and_closes_connection(tmp_path):
    database = Database(tmp_path / "rollback.db")
    database.initialize()
    connection = None
    try:
        with database.connection() as connection:
            connection.execute("UPDATE users_profile SET cash_balance = 1 WHERE id = 1")
            raise RuntimeError("fail transaction")
    except RuntimeError:
        pass

    with database.connection() as verify:
        assert verify.execute("SELECT cash_balance FROM users_profile").fetchone()[0] == 10000

    assert connection is not None
    try:
        connection.execute("SELECT 1")
    except sqlite3.ProgrammingError:
        pass
    else:
        raise AssertionError("connection should be closed after leaving context")
