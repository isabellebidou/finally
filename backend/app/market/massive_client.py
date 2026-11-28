"""Massive (Polygon.io) API client for real market data."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, timedelta

from massive import RESTClient
from massive.exceptions import BadResponse
from massive.rest.models import SnapshotMarketType

from .cache import PriceCache
from .interface import MarketDataSource, normalize_ticker

logger = logging.getLogger(__name__)

# End-of-day bars change once a day, so there is no point polling them often.
EOD_MIN_POLL_INTERVAL = 900.0  # 15 minutes
# How many calendar days to walk back looking for the latest trading day.
EOD_LOOKBACK_DAYS = 5


class MassiveDataSource(MarketDataSource):
    """MarketDataSource backed by the Massive (Polygon.io) REST API.

    One poll is one API call for all tracked tickers:

    - Snapshot mode (paid plans): GET /v2/snapshot/locale/us/markets/stocks/tickers.
      Price is last_trade.price, falling back to day.close and then prev_day.close.
    - EOD mode (free Basic plan, which returns 403 for snapshots): grouped daily
      bars for the most recent completed trading day. Selected automatically when
      the first snapshot request in start() fails with BadResponse.

    Rate limits:
      - Free tier: 5 req/min → EOD mode, polled every 15 minutes or more
      - Paid tiers: poll every 2-15s
    """

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        poll_interval: float = 15.0,
    ) -> None:
        self._api_key = api_key
        self._cache = price_cache
        self._interval = poll_interval
        self._tickers: list[str] = []
        self._task: asyncio.Task | None = None
        self._client: RESTClient | None = None
        self._eod_mode = False

    @property
    def eod_mode(self) -> bool:
        """True when polling end-of-day bars instead of snapshots."""
        return self._eod_mode

    async def start(self, tickers: list[str]) -> None:
        if self._task is not None:
            raise RuntimeError("MassiveDataSource already started")

        # retries=0: the poll loop already retries on its next tick, and SDK
        # retries would burn the free plan's 5 calls/min.
        self._client = RESTClient(api_key=self._api_key, retries=0)
        self._tickers = []
        for t in tickers:
            t = normalize_ticker(t)
            if t not in self._tickers:
                self._tickers.append(t)

        # Immediate first poll so the cache has data right away. A BadResponse
        # here (403 on the free plan) switches to EOD mode for good.
        if self._tickers:
            try:
                await self._fetch_and_store(raise_errors=True)
            except BadResponse as e:
                logger.warning("Snapshot endpoint unavailable (%s); switching to EOD mode", e)
                self._eod_mode = True
                await self._fetch_and_store()
            except Exception as e:
                logger.error("Massive initial poll failed: %s", e)

        self._task = asyncio.create_task(self._poll_loop(), name="massive-poller")
        logger.info(
            "Massive poller started: %d tickers, %.1fs interval, %s mode",
            len(self._tickers),
            self._effective_interval(),
            "EOD" if self._eod_mode else "snapshot",
        )

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._client = None
        logger.info("Massive poller stopped")

    async def add_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        if ticker not in self._tickers:
            # Rebind rather than mutate: a poll thread may hold the old list.
            self._tickers = [*self._tickers, ticker]
            logger.info("Massive: added ticker %s (will appear on next poll)", ticker)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = normalize_ticker(ticker)
        if ticker in self._tickers:
            self._tickers = [t for t in self._tickers if t != ticker]
            logger.info("Massive: removed ticker %s", ticker)
        self._cache.remove(ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    def _effective_interval(self) -> float:
        if self._eod_mode:
            return max(self._interval, EOD_MIN_POLL_INTERVAL)
        return self._interval

    async def _poll_loop(self) -> None:
        """Poll on interval. First poll already happened in start()."""
        while True:
            await asyncio.sleep(self._effective_interval())
            await self._poll_once()

    async def _poll_once(self) -> None:
        """Execute one poll cycle. Never raises: the loop retries next interval."""
        await self._fetch_and_store()

    async def _fetch_and_store(self, raise_errors: bool = False) -> None:
        if not self._tickers or not self._client:
            return

        # Snapshot the list on the event loop; the fetch runs in a worker thread.
        tickers = list(self._tickers)
        fetch = self._fetch_eod if self._eod_mode else self._fetch_snapshots
        try:
            # The Massive RESTClient is synchronous — run it in a thread.
            prices = await asyncio.to_thread(fetch, tickers)
        except Exception as e:
            if raise_errors:
                raise
            # Common failures: 401 (bad key), 429 (rate limit), network errors.
            logger.error("Massive poll failed: %s", e)
            return

        # Skip tickers removed while the request was in flight.
        current = set(self._tickers)
        for ticker, (price, ts) in prices.items():
            if ticker in current:
                self._cache.update(ticker=ticker, price=price, timestamp=ts)
        logger.debug("Massive poll: updated %d/%d tickers", len(prices), len(tickers))

    def _fetch_snapshots(self, tickers: list[str]) -> dict[str, tuple[float, float]]:
        """Snapshot mode: {ticker: (price, unix_seconds)}. Runs in a thread."""
        snapshots = self._client.get_snapshot_all(
            market_type=SnapshotMarketType.STOCKS,
            tickers=tickers,
        )
        out: dict[str, tuple[float, float]] = {}
        for snap in snapshots:
            parsed = parse_snapshot(snap)
            if parsed is None:
                logger.warning("Skipping snapshot without a price: %s", getattr(snap, "ticker", "?"))
                continue
            out[snap.ticker] = parsed
        return out

    def _fetch_eod(self, tickers: list[str]) -> dict[str, tuple[float, float]]:
        """EOD mode: latest completed trading day's closes. Runs in a thread.

        Walks back from yesterday: weekends and holidays return no rows.
        """
        wanted = set(tickers)
        day = date.today() - timedelta(days=1)
        for _ in range(EOD_LOOKBACK_DAYS):
            rows = self._client.get_grouped_daily_aggs(day.isoformat(), adjusted=True)
            if rows:
                out: dict[str, tuple[float, float]] = {}
                for r in rows:
                    if r.ticker in wanted and r.close:
                        ts = r.timestamp / 1e3 if r.timestamp else time.time()
                        out[r.ticker] = (r.close, ts)
                return out
            day -= timedelta(days=1)
        return {}


def parse_snapshot(snap) -> tuple[float, float] | None:
    """Extract (price, unix_seconds) from a TickerSnapshot, or None.

    Massive snapshot timestamps (last_trade.sip_timestamp, updated) are in
    nanoseconds.
    """
    lt = snap.last_trade
    if lt is not None and lt.price:
        if lt.sip_timestamp:
            return lt.price, lt.sip_timestamp / 1e9
        return lt.price, _ns_or_now(snap.updated)
    if snap.day is not None and snap.day.close:
        return snap.day.close, _ns_or_now(snap.updated)
    if snap.prev_day is not None and snap.prev_day.close:
        return snap.prev_day.close, time.time()
    return None


def _ns_or_now(ns: int | None) -> float:
    return ns / 1e9 if ns else time.time()
