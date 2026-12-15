"""Watchlist management. Market data tracking is kept in sync through the data source."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .config import DEFAULT_USER_ID
from .db import session, utc_now, write_lock
from .errors import AppError
from .market import MarketDataSource, PriceCache
from .portfolio import get_positions, get_watchlist_tickers, normalize_ticker

logger = logging.getLogger(__name__)


def list_watchlist(db_path: Path, cache: PriceCache) -> list[dict[str, Any]]:
    with session(db_path) as conn:
        tickers = get_watchlist_tickers(conn)
    out = []
    for ticker in tickers:
        update = cache.get(ticker)
        out.append(
            {
                "ticker": ticker,
                "price": update.price if update else None,
                "previous_price": update.previous_price if update else None,
                "change_percent": update.change_percent if update else None,
                "direction": update.direction if update else None,
            }
        )
    return out


async def add_to_watchlist(
    db_path: Path, source: MarketDataSource, ticker: str
) -> dict[str, Any]:
    ticker = normalize_ticker(ticker)
    with write_lock, session(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM watchlist WHERE user_id = ? AND ticker = ?",
            (DEFAULT_USER_ID, ticker),
        ).fetchone()
        if exists:
            raise AppError(409, "already_exists", f"{ticker} is already on the watchlist")

    # The data source may reject the ticker (for example Massive: unknown symbol).
    try:
        await source.add_ticker(ticker)
    except ValueError as exc:
        raise AppError(400, "unknown_ticker", str(exc) or f"Unknown ticker {ticker}") from exc

    with write_lock, session(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (user_id, ticker, added_at) VALUES (?, ?, ?)",
            (DEFAULT_USER_ID, ticker, utc_now()),
        )
    return {"ticker": ticker, "action": "add"}


async def remove_from_watchlist(
    db_path: Path, source: MarketDataSource, ticker: str
) -> dict[str, Any]:
    ticker = normalize_ticker(ticker)
    with write_lock, session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM watchlist WHERE user_id = ? AND ticker = ?",
            (DEFAULT_USER_ID, ticker),
        )
        if cur.rowcount == 0:
            raise AppError(404, "not_found", f"{ticker} is not on the watchlist")
        held = any(p["ticker"] == ticker for p in get_positions(conn))

    # Keep streaming a ticker while it is still held; otherwise stop tracking it.
    if not held:
        await source.remove_ticker(ticker)
    return {"ticker": ticker, "action": "remove"}
