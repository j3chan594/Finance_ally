"""Portfolio state: cash, positions, trades, valuation, and snapshots."""

from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path
from typing import Any

from .config import DEFAULT_USER_ID
from .db import session, utc_now, write_lock
from .errors import AppError
from .market import PriceCache

MAX_QUANTITY_DECIMALS = 4
SNAPSHOT_RETENTION_DAYS = 7


def normalize_ticker(raw: str) -> str:
    ticker = (raw or "").strip().upper()
    if not ticker or len(ticker) > 10 or not ticker.replace(".", "").replace("-", "").isalnum():
        raise AppError(400, "invalid_ticker", f"Invalid ticker: {raw!r}")
    return ticker


def validate_quantity(quantity: float) -> float:
    try:
        qty = float(quantity)
    except (TypeError, ValueError) as exc:
        raise AppError(400, "invalid_quantity", "Quantity must be a number") from exc
    if qty <= 0:
        raise AppError(400, "invalid_quantity", "Quantity must be greater than zero")
    if round(qty, MAX_QUANTITY_DECIMALS) != qty:
        raise AppError(400, "invalid_quantity", "Quantity allows at most 4 decimal places")
    return qty


def get_cash(conn: sqlite3.Connection) -> float:
    row = conn.execute(
        "SELECT cash_balance FROM users_profile WHERE id = ?", (DEFAULT_USER_ID,)
    ).fetchone()
    return float(row["cash_balance"]) if row else 0.0


def get_positions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT ticker, quantity, avg_cost FROM positions WHERE user_id = ? ORDER BY ticker",
        (DEFAULT_USER_ID,),
    ).fetchall()


def get_watchlist_tickers(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY rowid",
        (DEFAULT_USER_ID,),
    ).fetchall()
    return [r["ticker"] for r in rows]


def value_positions(
    positions: list[sqlite3.Row], cache: PriceCache
) -> tuple[list[dict[str, Any]], float]:
    """Return per-position valuation and total market value of all positions.

    Falls back to average cost when no live price exists yet.
    """
    out: list[dict[str, Any]] = []
    total_market = 0.0
    for p in positions:
        qty = float(p["quantity"])
        avg = float(p["avg_cost"])
        price = cache.get_price(p["ticker"])
        current = price if price is not None else avg
        market_value = qty * current
        cost_basis = qty * avg
        pnl = market_value - cost_basis
        pct = (current - avg) / avg * 100 if avg else 0.0
        total_market += market_value
        out.append(
            {
                "ticker": p["ticker"],
                "quantity": qty,
                "avg_cost": round(avg, 4),
                "current_price": round(current, 4),
                "market_value": round(market_value, 2),
                "unrealized_pnl": round(pnl, 2),
                "pct_change": round(pct, 4),
            }
        )
    return out, total_market


def portfolio_snapshot(db_path: Path, cache: PriceCache) -> dict[str, Any]:
    with session(db_path) as conn:
        cash = get_cash(conn)
        positions, total_market = value_positions(get_positions(conn), cache)
    total_value = round(cash + total_market, 2)
    unrealized = round(sum(p["unrealized_pnl"] for p in positions), 2)
    return {
        "cash_balance": round(cash, 2),
        "total_value": total_value,
        "unrealized_pnl": unrealized,
        "positions": positions,
    }


def record_snapshot(db_path: Path, cache: PriceCache) -> float:
    """Write the current total portfolio value to portfolio_snapshots. Returns the value."""
    with write_lock, session(db_path) as conn:
        cash = get_cash(conn)
        _, total_market = value_positions(get_positions(conn), cache)
        total = round(cash + total_market, 2)
        conn.execute(
            "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
            "VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, total, utc_now()),
        )
    return total


def prune_snapshots(db_path: Path) -> int:
    with write_lock, session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM portfolio_snapshots WHERE user_id = ? "
            "AND recorded_at < strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)",
            (DEFAULT_USER_ID, f"-{SNAPSHOT_RETENTION_DAYS} days"),
        )
        return cur.rowcount


def get_history(db_path: Path) -> list[dict[str, Any]]:
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT total_value, recorded_at FROM portfolio_snapshots "
            "WHERE user_id = ? ORDER BY recorded_at",
            (DEFAULT_USER_ID,),
        ).fetchall()
    return [{"total_value": r["total_value"], "recorded_at": r["recorded_at"]} for r in rows]


def execute_trade(
    db_path: Path,
    cache: PriceCache,
    tracked: set[str],
    ticker: str,
    side: str,
    quantity: float,
) -> dict[str, Any]:
    """Execute a market order at the current cache price. Raises AppError on rejection."""
    ticker = normalize_ticker(ticker)
    qty = validate_quantity(quantity)
    if side not in ("buy", "sell"):
        raise AppError(400, "invalid_side", "Side must be 'buy' or 'sell'")

    with write_lock, session(db_path) as conn:
        price = cache.get_price(ticker)
        if price is None:
            if ticker not in tracked:
                raise AppError(400, "unknown_ticker", f"{ticker} is not on the watchlist")
            raise AppError(503, "no_price", f"No price yet for {ticker}; try again shortly")

        cash = get_cash(conn)
        pos = conn.execute(
            "SELECT quantity, avg_cost FROM positions WHERE user_id = ? AND ticker = ?",
            (DEFAULT_USER_ID, ticker),
        ).fetchone()
        held = float(pos["quantity"]) if pos else 0.0
        now = utc_now()

        if side == "buy":
            cost = qty * price
            if cost > cash + 1e-9:
                raise AppError(
                    400,
                    "insufficient_cash",
                    f"Need ${cost:,.2f} to buy {qty:g} {ticker}; cash is ${cash:,.2f}",
                )
            new_qty = held + qty
            new_avg = ((held * float(pos["avg_cost"])) + cost) / new_qty if pos else price
            conn.execute(
                "INSERT INTO positions (user_id, ticker, quantity, avg_cost, updated_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id, ticker) DO UPDATE SET "
                "quantity = excluded.quantity, avg_cost = excluded.avg_cost, "
                "updated_at = excluded.updated_at",
                (DEFAULT_USER_ID, ticker, new_qty, new_avg, now),
            )
            conn.execute(
                "UPDATE users_profile SET cash_balance = ? WHERE id = ?",
                (cash - cost, DEFAULT_USER_ID),
            )
            new_cash = cash - cost
        else:
            if qty > held + 1e-9:
                raise AppError(
                    400,
                    "insufficient_shares",
                    f"Cannot sell {qty:g} {ticker}; only {held:g} held",
                )
            proceeds = qty * price
            remaining = round(held - qty, MAX_QUANTITY_DECIMALS)
            if remaining <= 0:
                conn.execute(
                    "DELETE FROM positions WHERE user_id = ? AND ticker = ?",
                    (DEFAULT_USER_ID, ticker),
                )
            else:
                conn.execute(
                    "UPDATE positions SET quantity = ?, updated_at = ? "
                    "WHERE user_id = ? AND ticker = ?",
                    (remaining, now, DEFAULT_USER_ID, ticker),
                )
            conn.execute(
                "UPDATE users_profile SET cash_balance = ? WHERE id = ?",
                (cash + proceeds, DEFAULT_USER_ID),
            )
            new_cash = cash + proceeds
            new_qty = remaining if remaining > 0 else 0.0
            new_avg = float(pos["avg_cost"]) if remaining > 0 else 0.0

        conn.execute(
            "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, side, qty, price, now),
        )

    # Snapshot immediately after the trade so the P&L chart reflects it.
    record_snapshot(db_path, cache)

    return {
        "trade": {"ticker": ticker, "side": side, "quantity": qty, "price": round(price, 4)},
        "cash_balance": round(new_cash, 2),
        "position": {"ticker": ticker, "quantity": new_qty, "avg_cost": round(new_avg, 4)},
    }
