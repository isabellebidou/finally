"""Execute LLM-requested actions: watchlist changes first, then trades.

Each action yields a result dict matching the Response Contract; one failure
does not stop the rest.
"""

from collections.abc import Callable
from inspect import isawaitable
from typing import Any

from .schema import LLMResponse

TradeFn = Callable[[str, str, float], Any]  # (ticker, side, quantity) -> trade dict
WatchFn = Callable[[str], Any]  # (ticker) -> anything


async def _run(fn: Callable, *args) -> Any:
    result = fn(*args)
    return await result if isawaitable(result) else result


def _result(type_: str, ticker: str, error: str | None, **fields) -> dict:
    base = {"type": type_, "ticker": ticker.strip().upper(),
            "status": "error" if error else "ok", "error": error,
            "side": None, "quantity": None, "price": None, "action": None}
    return base | fields


def _error_text(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    return str(detail if detail is not None else exc) or type(exc).__name__


async def execute_actions(
    response: LLMResponse,
    add_ticker: WatchFn,
    remove_ticker: WatchFn,
    trade: TradeFn,
) -> list[dict]:
    results = []
    for change in response.watchlist_changes:
        fn = add_ticker if change.action == "add" else remove_ticker
        try:
            await _run(fn, change.ticker)
            error = None
        except Exception as exc:
            error = _error_text(exc)
        results.append(_result("watchlist", change.ticker, error, action=change.action))
    for t in response.trades:
        price = None
        try:
            executed = await _run(trade, t.ticker, t.side, t.quantity)
            price = executed["price"]
            error = None
        except Exception as exc:
            error = _error_text(exc)
        results.append(
            _result("trade", t.ticker, error, side=t.side, quantity=t.quantity, price=price)
        )
    return results
