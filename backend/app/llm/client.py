"""LLM client: LiteLLM -> OpenRouter -> Cerebras, with structured output."""

import asyncio
import logging
import os

from litellm import completion
from pydantic import ValidationError

from .mock import mock_response
from .schema import LLMResponse

logger = logging.getLogger(__name__)

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
OPENAI_MODEL = "gpt-5.4-mini"  # default when OPENAI_API_KEY is set; override with LLM_MODEL
TIMEOUT_SECONDS = 30
PLACEHOLDERS = {"", "your-openrouter-api-key-here", "your-openai-api-key-here"}  # .env.example

FALLBACK_NO_KEY = "Chat is unavailable: set OPENAI_API_KEY or OPENROUTER_API_KEY to enable it."
FALLBACK_TIMEOUT = "Sorry, the assistant took too long to respond. Please try again."
FALLBACK_ERROR = "Sorry, I couldn't process that request. Please try again."


def is_mock() -> bool:
    return os.getenv("LLM_MOCK", "").strip().lower() == "true"


def parse_response(content: str | None) -> LLMResponse | None:
    """Parse the raw JSON content; None if malformed."""
    if not content:
        return None
    try:
        return LLMResponse.model_validate_json(content)
    except ValidationError:
        logger.warning("Invalid LLM output: %.200s", content)
        return None


def _has_key(name: str) -> bool:
    return os.getenv(name, "").strip() not in PLACEHOLDERS


def provider_kwargs() -> dict | None:
    """Model settings: OpenAI if its key is set, else OpenRouter/Cerebras, else None."""
    if _has_key("OPENAI_API_KEY"):
        return {"model": os.getenv("LLM_MODEL", "").strip() or OPENAI_MODEL}
    if _has_key("OPENROUTER_API_KEY"):
        return {"model": MODEL, "extra_body": EXTRA_BODY}
    return None


def _call_sync(messages: list[dict]) -> str | None:
    response = completion(
        messages=messages,
        response_format=LLMResponse,
        reasoning_effort="low",
        timeout=TIMEOUT_SECONDS,
        **provider_kwargs(),
    )
    return response.choices[0].message.content


async def get_llm_response(messages: list[dict], user_message: str) -> LLMResponse:
    """Return the structured response, or a friendly fallback with no actions."""
    if is_mock():
        return mock_response(user_message)
    if provider_kwargs() is None:
        return LLMResponse(message=FALLBACK_NO_KEY)
    try:
        content = await asyncio.wait_for(
            asyncio.to_thread(_call_sync, messages), timeout=TIMEOUT_SECONDS
        )
    except TimeoutError:
        return LLMResponse(message=FALLBACK_TIMEOUT)
    except Exception:
        logger.exception("LLM call failed")
        return LLMResponse(message=FALLBACK_ERROR)
    return parse_response(content) or LLMResponse(message=FALLBACK_ERROR)
