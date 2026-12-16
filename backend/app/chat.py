"""Chat flow: build context, call the LLM, run watchlist changes, and queue proposed trades.

Trades proposed by the LLM are not executed. Each one is stored as a pending trade until the
user confirms or rejects it. Watchlist changes run automatically.
"""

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


def _trade_entry(trade_id: str, ticker: str, side: str, quantity: float, status: str,
                 price: float | None = None, error: str | None = None) -> dict[str, Any]:
    return {
        "id": trade_id,
        "ticker": ticker,
        "side": side,
        "quantity": quantity,
        "status": status,
        "price": price,
        "error": error,
    }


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

    # 3. Call the LLM. Failure leaves the user message stored and changes nothing.
    reply: LLMResponse = await ask_llm(settings, messages, user_message)

    # 4. Watchlist changes run now, so the user can confirm a trade on a new ticker later.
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

    # 5. Trades become pending proposals. Nothing is bought or sold until the user confirms.
    assistant_id = str(uuid.uuid4())
    trade_entries = [
        _trade_entry(str(uuid.uuid4()), t.ticker.upper(), t.side, t.quantity, "pending")
        for t in reply.trades
    ]
    actions = {"trades": trade_entries, "watchlist_changes": watchlist_results}

    # 6. Store the assistant message and its pending trades.
    now = utc_now()
    with write_lock, session(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, ?, 'assistant', ?, ?, ?)",
            (assistant_id, DEFAULT_USER_ID, reply.message, json.dumps(actions), now),
        )
        for entry in trade_entries:
            conn.execute(
                "INSERT INTO pending_trades (id, user_id, chat_message_id, ticker, side, quantity, "
                "status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)",
                (entry["id"], DEFAULT_USER_ID, assistant_id, entry["ticker"], entry["side"],
                 entry["quantity"], now),
            )

    return {
        "message": reply.message,
        "trades": trade_entries,
        "watchlist_changes": watchlist_results,
    }


def _claim_pending_trade(db_path: Any, trade_id: str, new_status: str) -> dict[str, Any]:
    """Move a pending trade out of 'pending' so it can be acted on exactly once."""
    with write_lock, session(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM pending_trades WHERE id = ? AND user_id = ?",
            (trade_id, DEFAULT_USER_ID),
        ).fetchone()
        if row is None:
            raise AppError(404, "not_found", "No such trade")
        if row["status"] != "pending":
            raise AppError(409, "already_resolved", f"Trade is already {row['status']}")
        conn.execute("UPDATE pending_trades SET status = ? WHERE id = ?", (new_status, trade_id))
    return dict(row)


def _finish_pending_trade(db_path: Any, row: dict[str, Any], entry: dict[str, Any]) -> None:
    """Record the final status and copy it into the chat message that proposed the trade."""
    with write_lock, session(db_path) as conn:
        conn.execute(
            "UPDATE pending_trades SET status = ?, error = ? WHERE id = ?",
            (entry["status"], entry["error"], entry["id"]),
        )
        msg = conn.execute(
            "SELECT actions FROM chat_messages WHERE id = ?", (row["chat_message_id"],)
        ).fetchone()
        if msg and msg["actions"]:
            actions = json.loads(msg["actions"])
            actions["trades"] = [
                entry if t.get("id") == entry["id"] else t for t in actions.get("trades", [])
            ]
            conn.execute(
                "UPDATE chat_messages SET actions = ? WHERE id = ?",
                (json.dumps(actions), row["chat_message_id"]),
            )


def confirm_pending_trade(
    db_path: Any, cache: PriceCache, tracked: set[str], trade_id: str
) -> dict[str, Any]:
    """Execute a pending trade at the current price, with the same checks as a manual trade."""
    row = _claim_pending_trade(db_path, trade_id, "processing")
    try:
        result = execute_trade(db_path, cache, tracked, row["ticker"], row["side"], row["quantity"])
        entry = _trade_entry(
            trade_id, row["ticker"], row["side"], row["quantity"], "executed",
            price=result["trade"]["price"],
        )
    except AppError as exc:
        entry = _trade_entry(
            trade_id, row["ticker"], row["side"], row["quantity"], "failed", error=exc.detail
        )
    except Exception:
        entry = _trade_entry(
            trade_id, row["ticker"], row["side"], row["quantity"], "failed",
            error="Unexpected error while executing the trade",
        )
    _finish_pending_trade(db_path, row, entry)
    return entry


def reject_pending_trade(db_path: Any, trade_id: str) -> dict[str, Any]:
    row = _claim_pending_trade(db_path, trade_id, "rejected")
    entry = _trade_entry(trade_id, row["ticker"], row["side"], row["quantity"], "rejected")
    _finish_pending_trade(db_path, row, entry)
    return entry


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
