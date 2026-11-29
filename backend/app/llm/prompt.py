"""Build the LLM message list: system prompt, portfolio context, history, user message."""

import json

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant in a simulated trading workstation.
- Analyze portfolio composition, risk concentration and P&L.
- Suggest trades with brief reasoning.
- Execute trades (market orders, fractional shares allowed) only when the user asks or agrees.
- Change the watchlist only when the user asks or agrees.
- Be concise and data-driven.
- Actions run after your reply is written, so do not claim they succeeded; results appear later in history.
- Always respond with valid JSON: {"message": str, "trades": [{"ticker", "side": "buy"|"sell", "quantity"}], "watchlist_changes": [{"ticker", "action": "add"|"remove"}]}. Use empty lists when there are no actions."""


def _fmt(value: float | None) -> str:
    return "--" if value is None else f"{value:,.2f}"


def format_context(portfolio: dict, watchlist: list[dict]) -> str:
    lines = [
        f"Cash: ${_fmt(portfolio['cash_balance'])}",
        f"Total value: ${_fmt(portfolio['total_value'])}",
        f"Unrealized P&L: ${_fmt(portfolio['unrealized_pnl'])}",
        "Positions:",
    ]
    for p in portfolio["positions"] or []:
        lines.append(
            f"  {p['ticker']}: qty {p['quantity']}, avg cost {_fmt(p['avg_cost'])}, "
            f"price {_fmt(p['current_price'])}, value {_fmt(p['market_value'])}, "
            f"P&L {_fmt(p['unrealized_pnl'])} ({_fmt(p['pnl_percent'])}%)"
        )
    if not portfolio["positions"]:
        lines.append("  (none)")
    prices = ", ".join(f"{w['ticker']} {_fmt(w['price'])}" for w in watchlist)
    lines.append(f"Watchlist: {prices or '(empty)'}")
    return "\n".join(lines)


def _history_entry(row: dict) -> dict:
    content = row["content"]
    if row["role"] == "assistant" and row.get("actions"):
        actions = row["actions"]
        if not isinstance(actions, str):
            actions = json.dumps(actions)
        content = f"{content}\n[Action results: {actions}]"
    return {"role": row["role"], "content": content}


def build_messages(
    portfolio: dict, watchlist: list[dict], history: list[dict], user_message: str
) -> list[dict]:
    """history: prior chat rows, oldest first (role, content, actions)."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": "Current portfolio:\n" + format_context(portfolio, watchlist)},
        *(_history_entry(r) for r in history),
        {"role": "user", "content": user_message},
    ]
