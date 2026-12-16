"""LLM client: LiteLLM -> OpenRouter (Cerebras provider) with structured output, plus a mock."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from .config import Settings
from .errors import AppError

logger = logging.getLogger(__name__)

EXTRA_BODY = {"provider": {"order": ["cerebras"]}}

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant inside a simulated trading workstation.
You can see the user's portfolio, cash, watchlist and live prices in the context below.

Guidelines:
- Analyze portfolio composition, risk concentration and P&L when asked.
- Suggest trades with brief reasoning.
- Propose trades when the user asks for them or agrees to your suggestion. The user must confirm each
  trade before it runs, so describe trades as proposals (for example "I suggest buying 10 AAPL"),
  never as already executed.
- Manage the watchlist proactively (add tickers you recommend watching, remove ones the user drops).
- Be concise and data-driven.
- Trades are market orders filled at the current price. Only buy tickers that are on the watchlist
  or already held; add them to the watchlist first in the same reply if needed.
- Always respond with valid JSON matching this shape and nothing else:
  {"message": "<reply to the user>",
   "trades": [{"ticker": "AAPL", "side": "buy" | "sell", "quantity": 10}],
   "watchlist_changes": [{"ticker": "PYPL", "action": "add" | "remove"}]}
  Use empty lists when there is nothing to execute.
"""


class LLMTrade(BaseModel):
    ticker: str
    side: Literal["buy", "sell"]
    quantity: float = Field(gt=0)


class LLMWatchlistChange(BaseModel):
    ticker: str
    action: Literal["add", "remove"]


class LLMResponse(BaseModel):
    message: str
    trades: list[LLMTrade] = Field(default_factory=list)
    watchlist_changes: list[LLMWatchlistChange] = Field(default_factory=list)


def mock_response(user_message: str) -> LLMResponse:
    """Deterministic replies for E2E tests and offline development."""
    if "buy 10 aapl" in user_message.lower():
        return LLMResponse(
            message="I suggest buying 10 AAPL at market. Confirm the trade to execute it.",
            trades=[LLMTrade(ticker="AAPL", side="buy", quantity=10)],
        )
    return LLMResponse(message="This is a mock FinAlly reply. No trades were made.")


def warm_llm_client() -> None:
    """Import LiteLLM ahead of time. The first import takes ~10s, which must not
    count against the 30s request timeout."""
    import litellm  # noqa: F401


def _call_litellm(settings: Settings, messages: list[dict[str, str]]) -> str:
    from litellm import completion

    kwargs: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": messages,
        "reasoning_effort": "low",
        "extra_body": EXTRA_BODY,
        "api_key": settings.openrouter_api_key,
        "timeout": settings.llm_timeout_seconds,
    }
    try:
        response = completion(response_format=LLMResponse, **kwargs)
    except Exception as schema_exc:  # provider rejected the schema; fall back to JSON mode
        logger.warning("Structured output rejected, retrying in JSON mode: %s", schema_exc)
        response = completion(response_format={"type": "json_object"}, **kwargs)
    return response.choices[0].message.content or ""


async def ask_llm(settings: Settings, messages: list[dict[str, str]], user_message: str) -> LLMResponse:
    """Return a validated LLMResponse. Raises AppError(502) on any failure."""
    if settings.llm_mock:
        return mock_response(user_message)

    if not settings.openrouter_api_key:
        raise AppError(502, "llm_unavailable", "OPENROUTER_API_KEY is not set")

    try:
        raw = await asyncio.wait_for(
            asyncio.to_thread(_call_litellm, settings, messages),
            timeout=settings.llm_timeout_seconds,
        )
    except TimeoutError as exc:
        raise AppError(502, "llm_timeout", "The AI assistant timed out") from exc
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        raise AppError(502, "llm_failed", "The AI assistant request failed") from exc

    try:
        return LLMResponse.model_validate_json(_strip_code_fence(raw))
    except (ValidationError, ValueError) as exc:
        logger.error("LLM output did not validate: %s", raw[:500])
        raise AppError(502, "llm_invalid_output", "The AI assistant returned an invalid reply") from exc


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return text.strip()


def dumps_context(context: dict[str, Any]) -> str:
    return json.dumps(context, indent=2, default=str)
