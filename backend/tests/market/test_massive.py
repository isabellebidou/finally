"""Tests for MassiveDataSource.

Fixtures are real SDK models built with from_dict(), so attribute names and
units are checked against the massive SDK (a MagicMock would accept anything).
"""

import asyncio
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from massive.exceptions import BadResponse
from massive.rest.models import GroupedDailyAgg, TickerSnapshot

from app.market.cache import PriceCache
from app.market.massive_client import (
    EOD_MIN_POLL_INTERVAL,
    MassiveDataSource,
    parse_snapshot,
)

SIP_NS = 1605192894630916600  # lastTrade.t from the Massive docs (nanoseconds)
UPDATED_NS = 1605192900000000000


def snapshot(ticker: str, price: float | None = 190.5, *, day_close=None, prev_close=None,
             sip_ns: int | None = SIP_NS, updated_ns: int | None = UPDATED_NS) -> TickerSnapshot:
    """Build a real TickerSnapshot from the documented JSON shape."""
    d: dict = {"ticker": ticker}
    if updated_ns is not None:
        d["updated"] = updated_ns
    if price is not None:
        d["lastTrade"] = {"p": price, "s": 100, "x": 4}
        if sip_ns is not None:
            d["lastTrade"]["t"] = sip_ns
    if day_close is not None:
        d["day"] = {"c": day_close}
    if prev_close is not None:
        d["prevDay"] = {"c": prev_close}
    return TickerSnapshot.from_dict(d)


def grouped(ticker: str, close: float, t_ms: int = 1673298000000) -> GroupedDailyAgg:
    return GroupedDailyAgg.from_dict({"T": ticker, "c": close, "t": t_ms})


def make_source(cache: PriceCache | None = None, tickers=("AAPL",), **kw) -> MassiveDataSource:
    """A source with a mocked client, ready for _poll_once()."""
    source = MassiveDataSource("test-key", cache if cache is not None else PriceCache(), **kw)
    source._tickers = list(tickers)
    source._client = MagicMock()
    return source


# --- parse_snapshot -------------------------------------------------------


class TestParseSnapshot:
    def test_last_trade_price_and_ns_timestamp(self):
        assert parse_snapshot(snapshot("AAPL", 190.5)) == (190.5, SIP_NS / 1e9)

    def test_timestamp_is_seconds_not_ms(self):
        _, ts = parse_snapshot(snapshot("AAPL"))
        assert 1.6e9 < ts < 1.7e9  # Nov 2020, in Unix seconds

    def test_last_trade_without_timestamp_uses_updated(self):
        assert parse_snapshot(snapshot("AAPL", 10.0, sip_ns=None)) == (10.0, UPDATED_NS / 1e9)

    def test_falls_back_to_day_close(self):
        snap = snapshot("AAPL", price=None, day_close=20.5)
        assert snap.last_trade is None
        assert parse_snapshot(snap) == (20.5, UPDATED_NS / 1e9)

    def test_falls_back_to_prev_day_close(self):
        price, ts = parse_snapshot(snapshot("AAPL", price=None, prev_close=20.63))
        assert price == 20.63
        assert ts > 1.7e9  # now

    def test_no_price_at_all(self):
        assert parse_snapshot(snapshot("AAPL", price=None)) is None


# --- Snapshot mode --------------------------------------------------------


class TestSnapshotPolling:
    async def test_poll_updates_cache(self):
        cache = PriceCache()
        source = make_source(cache, ["AAPL", "GOOGL"])
        source._client.get_snapshot_all.return_value = [
            snapshot("AAPL", 190.5),
            snapshot("GOOGL", 175.25),
        ]
        await source._poll_once()
        assert cache.get_price("AAPL") == 190.5
        assert cache.get_price("GOOGL") == 175.25
        assert cache.get("AAPL").timestamp == SIP_NS / 1e9

    async def test_fetch_passes_tickers(self):
        source = make_source(tickers=["AAPL", "MSFT"])
        source._client.get_snapshot_all.return_value = []
        await source._poll_once()
        assert source._client.get_snapshot_all.call_args.kwargs["tickers"] == ["AAPL", "MSFT"]

    async def test_fetch_gets_a_copy_of_the_ticker_list(self):
        source = make_source(tickers=["AAPL"])
        source._client.get_snapshot_all.return_value = []
        await source._poll_once()
        passed = source._client.get_snapshot_all.call_args.kwargs["tickers"]
        assert passed == source._tickers and passed is not source._tickers

    async def test_snapshot_without_price_is_skipped(self):
        cache = PriceCache()
        source = make_source(cache, ["AAPL", "BAD"])
        source._client.get_snapshot_all.return_value = [
            snapshot("AAPL", 190.5),
            snapshot("BAD", price=None),
        ]
        await source._poll_once()
        assert cache.get_price("AAPL") == 190.5
        assert cache.get_price("BAD") is None

    async def test_unknown_ticker_gets_no_cache_entry(self):
        cache = PriceCache()
        source = make_source(cache, ["AAPL", "ZZZZ"])
        # Massive simply leaves unknown symbols out of the response
        source._client.get_snapshot_all.return_value = [snapshot("AAPL")]
        await source._poll_once()
        assert "ZZZZ" not in cache

    async def test_api_error_leaves_cache_unchanged(self):
        cache = PriceCache()
        cache.update("AAPL", 100.0)
        version = cache.version
        source = make_source(cache)
        source._client.get_snapshot_all.side_effect = BadResponse('{"status":"ERROR"}')
        await source._poll_once()  # Should not raise
        assert cache.get_price("AAPL") == 100.0
        assert cache.version == version

    async def test_ticker_removed_mid_poll_not_written(self):
        cache = PriceCache()
        source = make_source(cache, ["AAPL", "TSLA"])

        def fetch(**kw):
            # Simulate remove_ticker() happening while the request is in flight
            source._tickers = ["AAPL"]
            return [snapshot("AAPL"), snapshot("TSLA", 200.0)]

        source._client.get_snapshot_all.side_effect = fetch
        await source._poll_once()
        assert "AAPL" in cache
        assert "TSLA" not in cache

    async def test_poll_skipped_without_tickers_or_client(self):
        source = MassiveDataSource("k", PriceCache())
        await source._poll_once()  # no client, no tickers
        source._client = MagicMock()
        await source._poll_once()  # client, no tickers
        source._client.get_snapshot_all.assert_not_called()


# --- EOD mode (free plan) -------------------------------------------------


class TestEodMode:
    async def test_403_on_start_switches_to_eod(self):
        cache = PriceCache()
        source = MassiveDataSource("k", cache)
        client = MagicMock()
        client.get_snapshot_all.side_effect = BadResponse('{"status":"NOT_AUTHORIZED"}')
        client.get_grouped_daily_aggs.return_value = [grouped("AAPL", 325.12), grouped("MSFT", 1.0)]
        with patch("app.market.massive_client.RESTClient", return_value=client):
            await source.start(["AAPL"])
        try:
            assert source.eod_mode
            assert cache.get_price("AAPL") == 325.12
            assert cache.get("AAPL").timestamp == 1673298000.0  # ms → s
            assert "MSFT" not in cache  # not tracked
            assert source._effective_interval() >= EOD_MIN_POLL_INTERVAL
        finally:
            await source.stop()

    async def test_later_polls_use_eod(self):
        source = make_source()
        source._eod_mode = True
        source._client.get_grouped_daily_aggs.return_value = [grouped("AAPL", 10.0)]
        await source._poll_once()
        source._client.get_snapshot_all.assert_not_called()

    async def test_walks_back_over_weekend(self):
        cache = PriceCache()
        source = make_source(cache)
        source._eod_mode = True
        # Yesterday and the day before have no rows (weekend), then data
        source._client.get_grouped_daily_aggs.side_effect = [[], [], [grouped("AAPL", 99.0)]]
        await source._poll_once()
        assert cache.get_price("AAPL") == 99.0
        dates = [c.args[0] for c in source._client.get_grouped_daily_aggs.call_args_list]
        today = date.today()
        assert dates == [(today - timedelta(days=n)).isoformat() for n in (1, 2, 3)]

    async def test_gives_up_after_lookback(self):
        cache = PriceCache()
        source = make_source(cache)
        source._eod_mode = True
        source._client.get_grouped_daily_aggs.return_value = []
        await source._poll_once()
        assert len(cache) == 0
        assert source._client.get_grouped_daily_aggs.call_count == 5

    async def test_non_bad_response_on_start_does_not_switch(self):
        source = MassiveDataSource("k", PriceCache())
        client = MagicMock()
        client.get_snapshot_all.side_effect = ConnectionError("network down")
        with patch("app.market.massive_client.RESTClient", return_value=client):
            await source.start(["AAPL"])
        try:
            assert not source.eod_mode
            assert source._task is not None
        finally:
            await source.stop()


# --- Lifecycle and ticker management --------------------------------------


class TestLifecycle:
    async def test_start_polls_immediately_and_stop_cleans_up(self):
        cache = PriceCache()
        source = MassiveDataSource("k", cache, poll_interval=60.0)
        client = MagicMock()
        client.get_snapshot_all.return_value = [snapshot("AAPL", 190.0)]
        with patch("app.market.massive_client.RESTClient", return_value=client) as cls:
            await source.start(["aapl"])
        assert cls.call_args.kwargs["retries"] == 0
        assert cache.get_price("AAPL") == 190.0
        assert source._task is not None and not source._task.done()
        await source.stop()
        assert source._task is None
        assert source._client is None

    async def test_start_twice_raises(self):
        source = MassiveDataSource("k", PriceCache())
        with patch("app.market.massive_client.RESTClient"):
            await source.start([])
            try:
                with pytest.raises(RuntimeError):
                    await source.start([])
            finally:
                await source.stop()

    async def test_stop_is_idempotent(self):
        source = MassiveDataSource("k", PriceCache())
        await source.stop()
        await source.stop()

    async def test_poll_loop_polls_repeatedly(self):
        source = MassiveDataSource("k", PriceCache(), poll_interval=0.01)
        calls = 0

        async def fake_poll():
            nonlocal calls
            calls += 1

        source._poll_once = fake_poll
        task = asyncio.create_task(source._poll_loop())
        await asyncio.sleep(0.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert calls >= 2

    async def test_add_ticker_normalizes_and_dedupes(self):
        source = MassiveDataSource("k", PriceCache())
        await source.add_ticker(" tsla ")
        await source.add_ticker("TSLA")
        assert source.get_tickers() == ["TSLA"]

    async def test_add_ticker_rebinds_list(self):
        source = MassiveDataSource("k", PriceCache())
        before = source._tickers
        await source.add_ticker("AAPL")
        assert before == [] and source._tickers is not before

    async def test_remove_ticker_clears_cache(self):
        cache = PriceCache()
        source = MassiveDataSource("k", cache)
        source._tickers = ["AAPL", "TSLA"]
        cache.update("TSLA", 200.0)
        await source.remove_ticker("tsla")
        assert source.get_tickers() == ["AAPL"]
        assert "TSLA" not in cache

    async def test_remove_absent_ticker_is_noop(self):
        source = MassiveDataSource("k", PriceCache())
        source._tickers = ["AAPL"]
        await source.remove_ticker("NOPE")
        assert source.get_tickers() == ["AAPL"]
