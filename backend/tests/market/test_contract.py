"""Contract tests: both MarketDataSource implementations behave the same."""

from unittest.mock import MagicMock, patch

import pytest
from massive.rest.models import TickerSnapshot

from app.market.cache import PriceCache
from app.market.interface import MarketDataSource
from app.market.massive_client import MassiveDataSource
from app.market.simulator import SimulatorDataSource


def _fake_massive_client() -> MagicMock:
    """A client returning a real snapshot for every requested ticker."""
    client = MagicMock()
    client.get_snapshot_all.side_effect = lambda market_type, tickers: [
        TickerSnapshot.from_dict({"ticker": t, "lastTrade": {"p": 100.0, "t": 1_700_000_000_000_000_000}})
        for t in tickers
    ]
    return client


@pytest.fixture(params=["simulator", "massive"])
async def source(request):
    cache = PriceCache()
    if request.param == "simulator":
        src: MarketDataSource = SimulatorDataSource(cache, update_interval=60)
        await src.start(["AAPL", "googl"])
        yield src, cache
    else:
        src = MassiveDataSource("k", cache, poll_interval=60)
        with patch("app.market.massive_client.RESTClient", return_value=_fake_massive_client()):
            await src.start(["AAPL", "googl"])
            yield src, cache
    await src.stop()


async def test_start_fills_cache(source):
    src, cache = source
    assert set(src.get_tickers()) == {"AAPL", "GOOGL"}
    assert cache.get_price("AAPL") is not None
    assert cache.get_price("GOOGL") is not None


async def test_add_ticker_normalizes_and_is_idempotent(source):
    src, _ = source
    await src.add_ticker(" tsla ")
    await src.add_ticker("TSLA")
    assert src.get_tickers().count("TSLA") == 1


async def test_remove_ticker_updates_tickers_and_cache(source):
    src, cache = source
    await src.remove_ticker("aapl")
    assert "AAPL" not in src.get_tickers()
    assert "AAPL" not in cache
    await src.remove_ticker("AAPL")  # no-op when absent


async def test_start_twice_raises(source):
    src, _ = source
    with pytest.raises(RuntimeError):
        await src.start(["AAPL"])


async def test_stop_twice_is_safe(source):
    src, _ = source
    await src.stop()
    await src.stop()
