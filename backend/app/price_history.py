"""Minute-by-minute price samples for the 24-hour chart.

Each minute, the last cached price of every tracked ticker is written once. Rows older
than RETENTION_HOURS are deleted. Minute keys use a fixed UTC format, so string order
matches time order.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import DEFAULT_USER_ID
from .db import session, write_lock
from .market import PriceCache

RETENTION_HOURS = 24


def minute_key(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:00Z")


def record_minute_samples(db_path: Path, cache: PriceCache, tickers: set[str], now: float | None = None) -> int:
    """Write (or overwrite) the current minute's price for each ticker that has one."""
    minute = minute_key(time.time() if now is None else now)
    rows = []
    for ticker in sorted(tickers):
        price = cache.get_price(ticker)
        if price is not None:
            rows.append((DEFAULT_USER_ID, ticker, minute, price))
    if not rows:
        return 0
    with write_lock, session(db_path) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO price_samples (user_id, ticker, minute, price) VALUES (?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def prune_price_samples(db_path: Path, now: float | None = None) -> int:
    cutoff = minute_key((time.time() if now is None else now) - RETENTION_HOURS * 3600)
    with write_lock, session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM price_samples WHERE user_id = ? AND minute < ?",
            (DEFAULT_USER_ID, cutoff),
        )
        return cur.rowcount


def get_price_history(db_path: Path, ticker: str, now: float | None = None) -> list[dict[str, Any]]:
    cutoff = minute_key((time.time() if now is None else now) - RETENTION_HOURS * 3600)
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT minute, price FROM price_samples "
            "WHERE user_id = ? AND ticker = ? AND minute >= ? ORDER BY minute",
            (DEFAULT_USER_ID, ticker, cutoff),
        ).fetchall()
    return [{"time": r["minute"], "price": r["price"]} for r in rows]

