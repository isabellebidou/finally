# Market Data Backend: Code and Test Review

**Date:** 2026-11-28
**Scope:** `backend/app/market/` (8 modules), `backend/tests/` (7 test modules plus conftest), checked against
`PLAN.md`, `MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md`, `MASSIVE_API.md` and `MARKET_DATA_SUMMARY.md`.
**Method:** I read all the code and tests, ran the suite with coverage and lint, and reproduced each suspected
bug with a script against the installed `massive` 2.2.0 SDK. Statistical checks were run on the simulator.

---

## 1. Results

| Check | Result |
|---|---|
| `pytest` | **87 passed**, 0 failed, 1 warning (3.5s) |
| `ruff check app tests` | Clean |
| Coverage | **98%** overall |

| Module | Coverage | Uncovered |
|---|---|---|
| models, cache, factory, interface, seed_prices, massive_client | 100% | none |
| simulator.py | 98% | L149 (duplicate guard in `_add_ticker_internal`), L268-269 (exception branch in `_run_loop`) |
| stream.py | 92% | L38 (the route handler body), L86-87 (`CancelledError` branch) |

The warning: `test_massive.py::TestMassiveLifecycle::test_fetch_snapshots_calls_client` is a sync test inside
a class marked `@pytest.mark.asyncio`.

**Headline:** the simulator, cache, SSE stream and factory are sound and match the plan. **The Massive client
does not work with a real API key**, and the tests hide this because their mocks invent an attribute that the
SDK doesn't have. 100% coverage on `massive_client.py` is misleading here.

---

## 2. Findings

### Critical

**C1. Massive never writes a price: `last_trade.timestamp` does not exist** (`massive_client.py:101`)

The SDK's `LastTrade` model has `sip_timestamp`, `participant_timestamp` and `trf_timestamp`, but no
`timestamp`. I reproduced this with a real `TickerSnapshot.from_dict(...)` passed through the real `_poll_once`:

```
Skipping snapshot for AAPL: 'LastTrade' object has no attribute 'timestamp'
cache after poll: None
```

Each snapshot raises `AttributeError`, which is caught and logged as a warning. As a result, with a real key
the cache stays empty and every ticker shows "--". `MARKET_INTERFACE.md` section 5 already describes this bug,
but it is still in the code, and `MARKET_DATA_SUMMARY.md` says "all issues resolved".

Fix: use `snap.last_trade.sip_timestamp / 1e9`. The value is in **nanoseconds**, not milliseconds, so the
current `/ 1000.0` is also wrong (see C2). Use the fallbacks from `MARKET_INTERFACE.md` section 4: `day.close`
with `updated / 1e9`, then `prev_day.close`.

**C2. Wrong timestamp unit** (`massive_client.py:100`)

Even with the attribute name fixed, `/ 1000.0` treats the value as milliseconds. A nanosecond timestamp
divided by 1000 gives a "Unix seconds" value around 1.6e15, roughly 50 million years in the future. Per
`MASSIVE_API.md` section 4, use `/ 1e9`.

**C3. The tests confirm the bug instead of catching it** (`tests/market/test_massive.py:205-212`)

`_make_snapshot` builds a `MagicMock` and sets `snap.last_trade.timestamp = <ms>`. `MagicMock` accepts any
attribute, so the tests assert the same wrong field and wrong unit that the code uses.
`test_timestamp_conversion` and `test_timestamp_converted_from_ms` both "verify" the ms→s conversion.

Fix: build fixtures with `TickerSnapshot.from_dict(<JSON from MASSIVE_API.md 3.1>)`, or at least use
`MagicMock(spec=...)`, so attribute names are checked against the real SDK.

### High

**H1. A free-plan key fails every poll** (`massive_client.py`)

`MASSIVE_API.md` section 2 says Stocks Basic (free) returns **403** for snapshot endpoints. PLAN.md section 6
presents the free tier (poll every 15s) as supported. Today the free tier logs `Massive poll failed` forever
and never shows a price. Either add the EOD mode described in `MARKET_INTERFACE.md` section 4
(`get_grouped_daily_aggs`, walking back from yesterday, switched to after the first 403), or document clearly
that a paid plan is required.

**H2. The SDK's built-in retries use up the free rate limit** (`massive_client.py:42`)

`RESTClient(api_key=...)` keeps the SDK default of 3 retries on 429/5xx. At 5 calls/min, a single 429 can turn
into 4 calls. Pass `retries=0`: the poll loop already retries on its next tick.

**H3. The module-level `router` is shared across calls** (`stream.py:17`, `stream.py:26`)

`create_stream_router()` decorates the module-global `router`, so every call adds another `/prices` route to
the **same** object and returns it. I confirmed this:

```
same router: True routes: ['/api/stream/prices', '/api/stream/prices']
```

Starlette matches the first route, so a second app or test fixture with a new `PriceCache` silently streams
the **first** cache. This will cause problems once API tests create an app per test. Fix: create the
`APIRouter` inside the factory.

### Medium

**M1. `PriceCache.remove()` does not bump `version`** (`cache.py:62-65`)

The SSE loop only sends when `version` changes, so removing a ticker is not pushed by itself. With the
simulator, the next 500ms tick hides this. With Massive, a removed ticker stays in the client's view for up
to 15s. Also, events are full snapshots, so the frontend has to drop tickers that are missing from an event.
The frontend contract should say this. Fix: increment `_version` in `remove()` when a key was actually
removed.

**M2. The simulator does not normalise tickers; Massive does** (`simulator.py:243-255` vs
`massive_client.py:66,72`)

`MassiveDataSource.add_ticker(" tsla ")` stores `TSLA`. `SimulatorDataSource.add_ticker(" tsla ")` stores
`" tsla "`, which gets a random price and a separate cache key. The interface doc puts normalisation on the
caller, which is fine, but then the two implementations should behave the same. Either normalise in both,
preferably in a shared helper or in the ABC docstring contract, or in neither.

**M3. A list shared across threads in Massive** (`massive_client.py:121-123`)

`_fetch_snapshots` runs in a worker thread and passes `self._tickers` directly to the SDK. Meanwhile
`add_ticker` can `append` to that same list on the event loop. The race window is small, but the fix is
trivial: snapshot the list on the loop with `tickers = list(self._tickers)` and pass it to the thread.

**M4. `start()` is not guarded against a second call** (both sources)

The ABC says a second `start()` is "undefined behaviour". In practice it leaks the first background task,
which keeps writing to the cache after `stop()`. A one-line guard (`if self._task: return` or raise) would
remove that risk.

**M5. The SSE generator swallows `CancelledError`** (`stream.py:86-87`)

Catching `CancelledError` without re-raising it hides cancellation from Starlette and asyncio. Log it, then
re-raise, or use `try/finally` for the log line.

### Low

- **L1.** `cache.py:30`: `timestamp or time.time()` replaces a valid `0.0` with the current time. Use
  `timestamp if timestamp is not None else time.time()`.
- **L2.** `MassiveDataSource.remove_ticker` logs "removed" even when the ticker was absent. This is cosmetic
  only.
- **L3.** `PriceCache.version` is read without the lock. That is safe on GIL CPython. With free-threaded
  Python it should take the lock or use an atomic counter. The venv runs CPython 3.13 and the plan targets
  3.12, both with the GIL.
- **L4.** The SSE stream sends no keep-alive comment while nothing changes. Massive bumps the version on every
  poll, so this only matters if a poll fails repeatedly and a proxy times out the idle connection.
  `: ping\n\n` every ~15s would cover it.
- **L5.** The simulator and Massive add tickers differently. The simulator prices a new ticker at once;
  Massive waits up to 15s. This is documented and accepted, but it means a ticker the AI adds and trades in
  the same reply fails with Massive (PLAN.md section 9 acknowledges this).
- **L6.** `seed_prices.py`: `TICKER_PARAMS.get(ticker, dict(DEFAULT_PARAMS))` copies the default but returns
  the shared dict for known tickers. Nothing mutates it today, but `MappingProxyType` or a frozen dataclass
  would make that safe.

---

## 3. Simulator Verification (Passed)

With a fixed seed (`event_probability=0`, 20,000 steps), I ran these checks:

| Check | Expected | Measured |
|---|---|---|
| AAPL log-return std / (sigma·sqrt(dt)) | 1.00 | **0.99** |
| Corr AAPL-MSFT (tech) | 0.60 | **0.61** |
| Corr AAPL-JPM (cross) | 0.30 | **0.30** |
| Cholesky with 42 tickers (10 seeds + 32 unknown) | succeeds | **succeeds** |
| V flat ticks (cent rounding) | "several" | **28.5%** of ticks |

The GBM math, the correlation structure and positive-definiteness are correct. The V flat-tick rate is the
"known quirk" in `MARKET_SIMULATOR.md` section 7. It is acceptable, but at 28.5% it is high enough that V will
visibly flash less often than other tickers.

---

## 4. Test Suite Quality

### Strengths
- The tests are fast (3.5s) and isolated, with no network access or sleeps longer than 0.3s.
- The SSE generator tests use a clean `FakeRequest` and cover the retry directive, an empty cache,
  change-only sends, resends after updates and the payload shape.
- The factory covers unset, empty and whitespace keys.
- Cache and model behaviour are thoroughly covered.

### Weaknesses
1. **Mocks are not checked against the SDK** (C3). This is the one gap that let a critical bug through.
2. **Some tests are named for behaviour they don't test:**
   - `test_exception_resilience` (`test_simulator_source.py:96`) never injects an exception. Coverage shows
     the `except` branch (L268-269) is never run. Patch `sim.step` to raise once, then check that the loop
     keeps updating.
   - `test_custom_event_probability` has no assertions. Use `GBMSimulator(..., event_probability=1.0)` and
     assert that every tick moves 2-5%, and that `0.0` gives no jumps of that size.
3. **Duplicated tests in `test_massive.py`:** `TestMassiveLifecycle` repeats `TestMassiveDataSource`
   (timestamp conversion ×2, poll failure ×2, start/stop ×3). Merge them.
4. **The warning:** move `test_fetch_snapshots_calls_client` out of the `@pytest.mark.asyncio` class, or drop
   the class-level marks (`asyncio_mode = "auto"` already applies).
5. **Leftover `conftest.py`:** the `event_loop_policy` fixture is unnecessary with
   `asyncio_default_fixture_loop_scope` and is deprecated in newer pytest-asyncio. Remove it.
6. **Tests reach into private state:** `sim._tickers`, `sim._cholesky`, `source._task`, `source._client`.
   Some of this is acceptable, but `len(sim.get_tickers())` should replace `len(sim._tickers)`.
7. **Missing tests:**
   - Massive with real SDK models: snapshot mode, a `None` `last_trade` falling back to `day.close`, the EOD
     switch after a 403 (once built), the weekend walk-back, and an unknown ticker getting no cache entry
   - A statistical GBM test and a tech-vs-cross correlation test, like section 3 (`MARKET_SIMULATOR.md`
     section 8 lists these as missing)
   - A contract test parametrised over both sources (`MARKET_INTERFACE.md` section 6)
   - An HTTP-level SSE test through `TestClient`/`httpx`, which would also catch H3; L38 is uncovered
   - `PriceCache` under concurrent writers from threads
   - `remove()` reaching SSE clients (M1)
   - Ticker normalisation parity between the two sources (M2)

---

## 5. Documentation Consistency

- `MARKET_DATA_SUMMARY.md` is out of date and overstates the status. It says "73 tests" and "84%" (now 87
  and 98%), and "all issues resolved", while `MARKET_INTERFACE.md` section 5 lists open Massive bugs that are
  still in the code. Update it once C1-C3 and H1-H3 are fixed.
- `MARKET_INTERFACE.md` and `MASSIVE_API.md` are accurate and match the SDK. The code just hasn't caught up
  with them.
- `MARKET_SIMULATOR.md` matches the simulator code exactly.

---

## 6. Verdict and Priorities

The **simulator path is ready** for the rest of the platform. The **Massive path is not**: it fails silently
with any real key.

**Before integrating with the API and frontend:**
1. C1 + C2: use `sip_timestamp / 1e9`, with the `day.close` and `prev_day.close` fallbacks.
2. C3: rebuild the Massive fixtures from real SDK models.
3. H3: create the router inside `create_stream_router()`.
4. M1: bump `version` on `remove()`.

**Soon after:**
5. H1: free-plan EOD mode, or document that a paid plan is required.
6. H2: `RESTClient(retries=0)`.
7. M2-M5: normalisation parity, passing a copy of the ticker list to the thread, a `start()` guard, and
   re-raising `CancelledError`.
8. Fix the misnamed or assertion-free tests and add the missing tests in section 4.

**Then:** update `MARKET_DATA_SUMMARY.md` to reflect the real status.

---

## 7. Resolution (2026-11-28)

Every finding above has been fixed on branch `fix/market-data-review`, except L5, which is
accepted by design. After the fixes: **124 tests pass**, ruff is clean, and coverage is **99%**.

| Finding | Fix |
|---|---|
| C1, C2 | New `parse_snapshot()`: `last_trade.sip_timestamp / 1e9`, falling back to `day.close` + `updated / 1e9`, then `prev_day.close` |
| C3 | `test_massive.py` rewritten with `TickerSnapshot.from_dict` / `GroupedDailyAgg.from_dict` fixtures |
| H1 | EOD mode: the first `BadResponse` in `start()` switches to `get_grouped_daily_aggs`, walking back up to 5 days and polling every 15 min or more |
| H2 | `RESTClient(api_key=..., retries=0)` |
| H3 | `create_stream_router()` builds a new `APIRouter` per call |
| M1 | `PriceCache.remove()` bumps `version`; SSE also sends `{}` when the last ticker goes |
| M2 | Shared `normalize_ticker()` in `interface.py`, used by both sources (start/add/remove) |
| M3 | The poll passes a copy of the ticker list to the thread; `add_ticker` rebinds the list; results for tickers removed mid-poll are dropped |
| M4 | A second `start()` raises `RuntimeError` in both sources |
| M5 | The SSE generator re-raises `CancelledError` |
| L1 | `timestamp if timestamp is not None else time.time()` |
| L2 | Massive logs "removed" only when the ticker was tracked |
| L3 | `version` is read under the lock |
| L4 | `: ping` keep-alive comment after 15s idle |
| L5 | Not changed (accepted by design, PLAN.md section 9) |
| L6 | The simulator copies per-ticker params |
| Tests | Real exception injection; event-probability assertions; GBM statistical and correlation tests; contract test over both sources; route-handler SSE test; concurrent-writer test; duplicate Massive tests merged; class-level asyncio marks and the `event_loop_policy` fixture removed |

The simulator's `add_ticker` also no longer rewrites the cache for a ticker that is already
tracked.
