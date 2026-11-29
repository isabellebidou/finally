"""Chat routes: history and send message."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.llm.service import handle_chat
from app.llm.store import recent_messages

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1)


@router.get("")
async def get_chat() -> list[dict]:
    return recent_messages(50)


@router.post("")
async def post_chat(body: ChatIn) -> dict:
    return await handle_chat(body.message)
