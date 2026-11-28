"""Tests for the SSE streaming module."""

import json

import pytest

from app.market.cache import PriceCache
from app.market.stream import _generate_events, create_stream_router


class FakeRequest:
    """Minimal Request stand-in: disconnects after `connected_checks` checks."""

    def __init__(self, connected_checks: int = 1, host: str | None = "127.0.0.1"):
        self._remaining = connected_checks
        self.client = type("C", (), {"host": host})() if host else None

    async def is_disconnected(self) -> bool:
        if self._remaining <= 0:
            return True
        self._remaining -= 1
        return False


async def _collect(cache, request, interval=0.0):
    return [chunk async for chunk in _generate_events(cache, request, interval=interval)]


class TestGenerateEvents:
    async def test_first_chunk_is_retry_directive(self):
        chunks = await _collect(PriceCache(), FakeRequest(0))
        assert chunks == ["retry: 1000\n\n"]

    async def test_empty_cache_sends_no_data(self):
        chunks = await _collect(PriceCache(), FakeRequest(2))
        assert chunks == ["retry: 1000\n\n"]

    async def test_emits_all_prices_as_json(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        cache.update("GOOGL", 175.0)
        chunks = await _collect(cache, FakeRequest(1))
        assert len(chunks) == 2
        assert chunks[1].startswith("data: ") and chunks[1].endswith("\n\n")
        payload = json.loads(chunks[1][len("data: "):])
        assert set(payload) == {"AAPL", "GOOGL"}
        for key in ("ticker", "price", "previous_price", "timestamp",
                    "change", "change_percent", "direction"):
            assert key in payload["AAPL"]

    async def test_only_sends_when_cache_changed(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        chunks = await _collect(cache, FakeRequest(3))
        assert len([c for c in chunks if c.startswith("data:")]) == 1

    async def test_sends_again_after_update(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)

        class UpdatingRequest(FakeRequest):
            async def is_disconnected(self):
                cache.update("AAPL", cache.get_price("AAPL") + 1)
                return await super().is_disconnected()

        chunks = await _collect(cache, UpdatingRequest(3))
        assert len([c for c in chunks if c.startswith("data:")]) == 3

    async def test_unknown_client_host(self):
        chunks = await _collect(PriceCache(), FakeRequest(0, host=None))
        assert chunks == ["retry: 1000\n\n"]


class TestStreamRouter:
    def test_router_registers_prices_route(self):
        router = create_stream_router(PriceCache())
        paths = [r.path for r in router.routes]
        assert "/api/stream/prices" in paths


class TestRemovalAndKeepalive:
    async def test_removal_is_pushed(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)
        cache.update("TSLA", 250.0)

        class RemovingRequest(FakeRequest):
            calls = 0

            async def is_disconnected(self):
                RemovingRequest.calls += 1
                if RemovingRequest.calls == 2:
                    cache.remove("TSLA")
                return await super().is_disconnected()

        chunks = await _collect(cache, RemovingRequest(2))
        events = [json.loads(c[len("data: "):]) for c in chunks if c.startswith("data:")]
        assert [set(e) for e in events] == [{"AAPL", "TSLA"}, {"AAPL"}]

    async def test_removing_last_ticker_sends_empty_event(self):
        cache = PriceCache()
        cache.update("AAPL", 190.0)

        class RemovingRequest(FakeRequest):
            calls = 0

            async def is_disconnected(self):
                RemovingRequest.calls += 1
                if RemovingRequest.calls == 2:
                    cache.remove("AAPL")
                return await super().is_disconnected()

        chunks = await _collect(cache, RemovingRequest(2))
        assert [c for c in chunks if c.startswith("data:")][-1] == "data: {}\n\n"

    async def test_keepalive_when_idle(self):
        cache = PriceCache()
        chunks = [
            c async for c in _generate_events(cache, FakeRequest(3), interval=0.0, keepalive=0.0)
        ]
        assert ": ping\n\n" in chunks

    async def test_no_keepalive_before_timeout(self):
        chunks = [
            c async for c in _generate_events(PriceCache(), FakeRequest(3), interval=0.0,
                                               keepalive=3600)
        ]
        assert ": ping\n\n" not in chunks

    async def test_cancellation_propagates(self):
        import asyncio

        cache = PriceCache()
        cache.update("AAPL", 1.0)
        gen = _generate_events(cache, FakeRequest(10_000), interval=10)

        async def consume():
            async for _ in gen:
                pass

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


class TestRouterIsolation:
    def test_each_call_returns_a_new_router(self):
        r1 = create_stream_router(PriceCache())
        r2 = create_stream_router(PriceCache())
        assert r1 is not r2
        assert [r.path for r in r2.routes] == ["/api/stream/prices"]

    async def test_endpoint_streams_its_own_cache(self):
        """Call the real route handler: each router must read the cache it was built with."""
        c1, c2 = PriceCache(), PriceCache()
        c1.update("AAPL", 1.0)
        c2.update("MSFT", 2.0)
        create_stream_router(c1)
        router = create_stream_router(c2)
        endpoint = router.routes[0].endpoint

        response = await endpoint(FakeRequest(1))
        assert response.media_type == "text/event-stream"
        assert response.headers["cache-control"] == "no-cache"
        chunks = [c async for c in response.body_iterator]
        payload = json.loads(chunks[1][len("data: "):])
        assert set(payload) == {"MSFT"}
