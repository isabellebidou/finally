# Backend — Developer Guide

## Project Setup

```bash
cd backend
uv sync --extra dev   # Install all dependencies including test/lint tools
```

## Market Data API

The market data subsystem lives in `app/market/`. Use these imports:

```python
from app.market import PriceCache, PriceUpdate, MarketDataSource, create_market_data_source, normalize_ticker
```

### Core Types

- **`PriceUpdate`** — Immutable dataclass: `ticker`, `price`, `previous_price`, `timestamp`, plus properties `change`, `change_percent`, `direction` ("up"/"down"/"flat"), and `to_dict()` for JSON serialization.

- **`PriceCache`** — Thread-safe in-memory store. Key methods:
  - `update(ticker, price, timestamp=None) -> PriceUpdate`
  - `get(ticker) -> PriceUpdate | None`
  - `get_price(ticker) -> float | None`
  - `get_all() -> dict[str, PriceUpdate]`
  - `remove(ticker)` — also bumps `version` when something was removed
  - `version` property — monotonic counter, increments on every update or removal (for SSE change detection)

- **`MarketDataSource`** — Abstract interface implemented by `SimulatorDataSource` and `MassiveDataSource`. Lifecycle: `start(tickers)` (once; a second call raises `RuntimeError`) -> `add_ticker()` / `remove_ticker()` -> `stop()`. Both sources normalize tickers with `normalize_ticker()` (strip + uppercase).

- **`create_market_data_source(cache)`** — Factory. Returns `MassiveDataSource` if `MASSIVE_API_KEY` is set, otherwise `SimulatorDataSource`. Massive uses snapshots on paid plans and switches to end-of-day bars automatically when snapshots return an error on `start()` (free plan).

### SSE Streaming

```python
from app.market import create_stream_router

router = create_stream_router(price_cache)  # Returns a new FastAPI APIRouter per call
# Endpoint: GET /api/stream/prices (text/event-stream)
# Each event is a full snapshot of all tickers; a missing ticker was removed.
# Sends `: ping` comments after 15s idle.
```

### Seed Data

Default tickers: AAPL, GOOGL, MSFT, AMZN, TSLA, NVDA, META, JPM, V, NFLX. Seed prices and per-ticker volatility/drift params are in `app/market/seed_prices.py`.

## Running Tests

```bash
uv run --extra dev pytest -v              # All tests
uv run --extra dev pytest --cov=app       # With coverage
uv run --extra dev ruff check app/ tests/ # Lint
```

## Demos

```bash
uv run market_data_demo.py   # Live terminal dashboard with simulated prices
uv run python -m demo        # Browser demo at http://localhost:8000 (--port to change)
```

The browser demo (`demo/`) is a minimal FastAPI app wired as in `planning/MARKET_INTERFACE.md`
section 3: lifespan start/stop, `/api/stream/prices`, `/api/health`, and an **in-memory**
`/api/watchlist` (GET/POST/DELETE, same contract as PLAN.md, no database). `demo/static/index.html`
is a self-contained page: live grid with price flashes, sparklines, a selected-ticker chart, a
connection dot, add/remove tickers, a "simulate disconnect" button and the raw SSE payload.
It uses Massive when `MASSIVE_API_KEY` is set. It is not part of the `app` package; the real
frontend will replace it.
