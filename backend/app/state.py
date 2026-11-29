"""Process-wide runtime state, set up in the FastAPI lifespan.

Access attributes through the module (`state.price_cache`) so tests can swap them.
"""

from __future__ import annotations

from app.market import MarketDataSource, PriceCache

price_cache: PriceCache = PriceCache()
market: MarketDataSource | None = None
