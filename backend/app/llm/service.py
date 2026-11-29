"""Chat orchestration: context -> LLM -> actions -> persistence."""

from app.portfolio.service import execute_trade, get_portfolio
from app.watchlist.service import add_to_watchlist, list_watchlist, remove_from_watchlist

from .actions import execute_actions
from .client import get_llm_response
from .prompt import build_messages
from .store import recent_messages, save_message

HISTORY_LIMIT = 20


async def _trade(ticker: str, side: str, quantity: float) -> dict:
    return (await execute_trade(ticker, side, quantity))["trade"]


async def handle_chat(user_message: str) -> dict:
    history = recent_messages(HISTORY_LIMIT)
    messages = build_messages(get_portfolio(), list_watchlist(), history, user_message)
    save_message("user", user_message)
    response = await get_llm_response(messages, user_message)
    actions = await execute_actions(response, add_to_watchlist, remove_from_watchlist, _trade)
    save_message("assistant", response.message, actions)
    return {"message": response.message, "actions": actions}
