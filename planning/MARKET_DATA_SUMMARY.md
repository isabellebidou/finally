# Market Data Backend — Summary

**Status:** Complete and tested. The 2026-11-28 review (`MARKET_DATA_REVIEW.md`) found that the
Massive client never produced a price with a real key; that and every other finding are fixed
(see section 7 of the review).

## What Was Built

A complete market data subsystem in `backend/app/market/` (8 modules, ~500 lines) providing live price simulation and real market data via a unified interface.

### Architecture

```
MarketDataSource (ABC)
├── SimulatorDataSource  →  GBM simulator (default, no API key needed)
└── MassiveDataSource    →  Polygon.io REST poller (when MASSIVE_API_KEY set)
        │
        ▼
   PriceCache (thread-safe, in-memory)
        │
        ├──→ SSE stream endpoint (/api/stream/prices)
        ├──→ Portfolio valuation
        └──→ Trade execution
```

### Modules

| File | Purpose |
|------|---------|
| `models.py` | `PriceUpdate` — immutable frozen dataclass (ticker, price, previous_price, timestamp, change, direction) |
| `interface.py` | `MarketDataSource` — abstract base class defining `start/stop/add_ticker/remove_ticker/get_tickers` |
| `cache.py` | `PriceCache` — thread-safe price store with version counter for SSE change detection |
| `seed_prices.py` | Realistic seed prices, per-ticker GBM params (drift/volatility), correlation groups |
| `simulator.py` | `GBMSimulator` (Geometric Brownian Motion with Cholesky-correlated moves) + `SimulatorDataSource` |
| `massive_client.py` | `MassiveDataSource` — REST poller: snapshots on paid plans, end-of-day grouped bars on the free plan (auto-detected) |
| `factory.py` | `create_market_data_source()` — selects simulator or Massive based on `MASSIVE_API_KEY` env var |
| `stream.py` | `create_stream_router()` — FastAPI SSE endpoint factory using version-based change detection |

### Key Design Decisions

- **Strategy pattern** — both data sources implement the same ABC; downstream code is source-agnostic
- **PriceCache as single point of truth** — producers write, consumers read; no direct coupling
- **GBM with correlated moves** — Cholesky decomposition of sector-based correlation matrix; tech stocks correlate at 0.6, finance at 0.5, cross-sector at 0.3
- **Random shock events** — ~0.1% chance per tick per ticker of a 2-5% move for visual drama
- **SSE over WebSockets** — simpler, one-way push, universal browser support

## Test Suite

**124 tests, all passing. 99% coverage** (the only uncovered line is a defensive duplicate guard
in `GBMSimulator._add_ticker_internal`). 8 test modules in `backend/tests/market/`:

| Module | What it covers |
|--------|----------------|
| test_models.py | `PriceUpdate` maths, serialisation, immutability |
| test_cache.py | `PriceCache` updates, removal bumping `version`, concurrent writers |
| test_simulator.py | GBM statistics (std, drift, correlations), random events, Cholesky up to 40 tickers |
| test_simulator_source.py | Simulator lifecycle, exception resilience, ticker normalisation |
| test_massive.py | Massive with real SDK models: snapshot parsing and fallbacks, EOD mode, weekend walk-back |
| test_contract.py | The same lifecycle contract run against both sources |
| test_stream.py | SSE events, removal push, keep-alive, cancellation, per-call routers |
| test_factory.py | Source selection from `MASSIVE_API_KEY` |

## Review History

- **2026-02-10** (`archive/MARKET_DATA_REVIEW.md`): 7 issues, all fixed (build config, lazy imports,
  SSE return type, `get_tickers()`, correlation constants, unused imports, Massive mocks).
- **2026-11-28** (`MARKET_DATA_REVIEW.md`): 3 critical, 3 high, 5 medium and 6 low findings, plus
  test-suite gaps. All fixed except L5 (Massive prices a new ticker only on the next poll), which
  is accepted by design.

## Demo

A Rich terminal demo is available at `backend/market_data_demo.py`:

```bash
cd backend
uv run market_data_demo.py
```

Displays a live-updating dashboard with all 10 tickers, sparklines, color-coded direction arrows, and an event log for notable price moves. Runs 60 seconds or until Ctrl+C.

## Usage for Downstream Code

```python
from app.market import PriceCache, create_market_data_source

# Startup
cache = PriceCache()
source = create_market_data_source(cache)  # Reads MASSIVE_API_KEY
await source.start(["AAPL", "GOOGL", "MSFT", ...])

# Read prices
update = cache.get("AAPL")          # PriceUpdate or None
price = cache.get_price("AAPL")     # float or None
all_prices = cache.get_all()        # dict[str, PriceUpdate]

# Dynamic watchlist
await source.add_ticker("TSLA")
await source.remove_ticker("GOOGL")

# Shutdown
await source.stop()
```
