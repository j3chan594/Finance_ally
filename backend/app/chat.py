"""Chat flow: build context, call the LLM, auto-execute actions, and persist the exchange."""

from __future__ import annotations

import json
import uuid
from typing import Any

from .config import DEFAULT_USER_ID, Settings
from .db import session, utc_now, write_lock
from .errors import AppError
from .llm import SYSTEM_PROMPT, LLMResponse, ask_llm, dumps_context
from .market import MarketDataSource, PriceCache
from .portfolio import (
    execute_trade,
    get_cash,
    get_positions,
    get_watchlist_tickers,
    value_positions,
)
from .watchlist import add_to_watchlist, remove_from_watchlist

HISTORY_LIMIT = 20
CHAT_LIST_LIMIT = 50


def _build_context(conn: Any, cache: PriceCache) -> dict[str, Any]:
    cash = get_cash(conn)
    positions, total_market = value_positions(get_positions(conn), cache)
    watch = []
    for ticker in get_watchlist_tickers(conn):
        price = cache.get_price(ticker)
        watch.append({"ticker": ticker, "price": price})
    return {
        "cash_balance": round(cash, 2),
        "total_value": round(cash + total_market, 2),
        "positions": positions,
        "watchlist": watch,
    }


def _load_history(conn: Any) -> list[dict[str, str]]:
    rows = conn.execute(
        "SELECT role, content FROM chat_messages WHERE user_id = ? "
        "ORDER BY created_at DESC, rowid DESC LIMIT ?",
        (DEFAULT_USER_ID, HISTORY_LIMIT),
    ).fetchall()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]


async def handle_chat(
    settings: Settings,
    db_path: Any,
    cache: PriceCache,
    source: MarketDataSource,
    tracked: set[str],
    user_message: str,
) -> dict[str, Any]:
    user_message = (user_message or "").strip()
    if not user_message:
        raise AppError(400, "invalid_message", "Message must not be empty")

    # 1. Store the user message before calling the LLM.
    with write_lock, session(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, 'user', ?, NULL, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, user_message, utc_now()),
        )
        context = _build_context(conn, cache)
        history = _load_history(conn)

    # 2. Build the prompt: system, portfolio context, then history (which ends with this message).
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": "Current portfolio context:\n" + dumps_context(context)},
        *history,
    ]

    # 3. Call the LLM. Failure leaves the user message stored and executes nothing.
    reply: LLMResponse = await ask_llm(settings, messages, user_message)

    # 4. Execute watchlist changes first (so a new ticker can be traded), then trades.
    watchlist_results: list[dict[str, Any]] = []
    for change in reply.watchlist_changes:
        entry = {"ticker": change.ticker.upper(), "action": change.action}
        try:
            if change.action == "add":
                await add_to_watchlist(db_path, source, change.ticker)
                tracked.add(entry["ticker"])
            else:
                await remove_from_watchlist(db_path, source, change.ticker)
            entry.update(status="executed", error=None)
        except AppError as exc:
            entry.update(status="failed", error=exc.detail)
        watchlist_results.append(entry)

    trade_results: list[dict[str, Any]] = []
    for trade in reply.trades:
        entry = {
            "ticker": trade.ticker.upper(),
            "side": trade.side,
            "quantity": trade.quantity,
        }
        try:
            result = execute_trade(
                db_path, cache, tracked, trade.ticker, trade.side, trade.quantity
            )
            entry.update(status="executed", price=result["trade"]["price"], error=None)
        except AppError as exc:
            entry.update(status="failed", price=None, error=exc.detail)
        trade_results.append(entry)

    actions = {"trades": trade_results, "watchlist_changes": watchlist_results}

    # 5. Store the assistant message with its action results.
    with write_lock, session(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, 'assistant', ?, ?, ?)",
            (
                str(uuid.uuid4()),
                DEFAULT_USER_ID,
                reply.message,
                json.dumps(actions),
                utc_now(),
            ),
        )

    return {
        "message": reply.message,
        "trades": trade_results,
        "watchlist_changes": watchlist_results,
    }


def load_chat_history(db_path: Any) -> list[dict[str, Any]]:
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT id, role, content, actions, created_at FROM chat_messages "
            "WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (DEFAULT_USER_ID, CHAT_LIST_LIMIT),
        ).fetchall()
    out = []
    for r in reversed(rows):
        out.append(
            {
                "id": r["id"],
                "role": r["role"],
                "content": r["content"],
                "actions": json.loads(r["actions"]) if r["actions"] else None,
                "created_at": r["created_at"],
            }
        )
    return out
