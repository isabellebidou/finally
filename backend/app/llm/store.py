"""chat_messages persistence."""

import json

from app.db import connect, now_iso


def save_message(role: str, content: str, actions: list[dict] | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO chat_messages (role, content, actions, created_at) VALUES (?, ?, ?, ?)",
            (role, content, None if actions is None else json.dumps(actions), now_iso()),
        )


def recent_messages(limit: int) -> list[dict]:
    """Latest `limit` messages, oldest first, with actions decoded."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, role, content, actions, created_at FROM "
            "(SELECT * FROM chat_messages ORDER BY id DESC LIMIT ?) ORDER BY id",
            (limit,),
        ).fetchall()
    return [dict(r) | {"actions": json.loads(r["actions"]) if r["actions"] else None} for r in rows]
