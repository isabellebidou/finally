"""Deterministic mock responses for LLM_MOCK=true (PLAN.md section 9)."""

from .schema import LLMResponse, TradeRequest, WatchlistChange


def mock_response(message: str) -> LLMResponse:
    text = message.lower()
    if "buy" in text:
        return LLMResponse(
            message="Buying 1 share of AAPL.",
            trades=[TradeRequest(ticker="AAPL", side="buy", quantity=1)],
        )
    if "sell" in text:
        return LLMResponse(
            message="Selling 1 share of AAPL.",
            trades=[TradeRequest(ticker="AAPL", side="sell", quantity=1)],
        )
    if "add" in text:
        return LLMResponse(
            message="Adding PYPL to your watchlist.",
            watchlist_changes=[WatchlistChange(ticker="PYPL", action="add")],
        )
    if "remove" in text:
        return LLMResponse(
            message="Removing PYPL from your watchlist.",
            watchlist_changes=[WatchlistChange(ticker="PYPL", action="remove")],
        )
    return LLMResponse(message="I'm FinAlly, your trading assistant (mock mode).")
