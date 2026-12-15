"""Backfill the 24-hour chart with 1-minute bars from Twelve Data.

Twelve Data returns bar times in New York time. Each bar time is converted to UTC before
it is stored, so the minute keys match the ones written by the sampler.

The basic plan allows 8 calls per minute, so calls are spaced 7.6 seconds apart. Twelve
Data returns about 1000 bars per call, which covers several trading sessions.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import DEFAULT_USER_ID
from .db import session, write_lock
from .market.limiter import CallLimiter
from .price_history import RETENTION_HOURS, minute_key

logger = logging.getLogger(__name__)

TWELVEDATA_URL = "https://api.twelvedata.com/time_series"
EXCHANGE_TZ = ZoneInfo("America/New_York")
CALL_INTERVAL_SECONDS = 10.0  # 6 calls per minute, under the basic plan's 8 per minute
RETRY_DELAY_SECONDS = 60.0
OUTPUT_SIZE = 1000
REQUEST_TIMEOUT_SECONDS = 15


def exchange_time_to_epoch(text: str) -> float:
    """Convert a Twelve Data bar time ('2026-12-15 15:59:00', New York time) to UNIX seconds."""
    local = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=EXCHANGE_TZ)
    return local.timestamp()


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def _redact(exc: Exception, secret: str) -> str:
    return str(exc).replace(secret, "***")


def fetch_minute_bars(api_key: str, ticker: str, now: float) -> list[tuple[float, float]]:
    """Return (UNIX seconds, close) for 1-minute bars within the retention window."""
    query = urllib.parse.urlencode(
        {"symbol": ticker, "interval": "1min", "outputsize": OUTPUT_SIZE, "apikey": api_key}
    )
    payload = _get_json(f"{TWELVEDATA_URL}?{query}")
    if payload.get("status") == "error":
        raise ValueError(payload.get("message", "Twelve Data returned an error"))

    cutoff = now - RETENTION_HOURS * 3600
    bars: list[tuple[float, float]] = []
    for row in payload.get("values", []):
        epoch = exchange_time_to_epoch(row["datetime"])
        if epoch >= cutoff:
            bars.append((epoch, float(row["close"])))
    return bars


def store_bars(db_path: Path, ticker: str, bars: list[tuple[float, float]]) -> int:
    """Write bars as minute samples. A bar replaces any sample already stored for its minute."""
    rows = [(DEFAULT_USER_ID, ticker, minute_key(epoch), price) for epoch, price in bars]
    if not rows:
        return 0
    with write_lock, session(db_path) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO price_samples (user_id, ticker, minute, price) VALUES (?, ?, ?, ?)",
            rows,
        )
    return len(rows)


async def _backfill_pass(
    db_path: Path, api_key: str, tickers: list[str], limiter: CallLimiter
) -> tuple[int, list[str]]:
    """Fetch and store each ticker once. Returns (samples stored, tickers that failed)."""
    stored = 0
    failed: list[str] = []
    for ticker in tickers:
        await limiter.wait()
        try:
            bars = await asyncio.to_thread(fetch_minute_bars, api_key, ticker, time.time())
            stored += await asyncio.to_thread(store_bars, db_path, ticker, bars)
            logger.info("Backfill: %s stored %d minute bars", ticker, len(bars))
        except Exception as exc:
            logger.error("Backfill failed for %s: %s", ticker, _redact(exc, api_key))
            failed.append(ticker)
    return stored, failed


async def backfill_history(db_path: Path, api_key: str, tickers: set[str]) -> int:
    """Fetch recent 1-minute bars for each ticker, paced. Failed tickers are retried once."""
    limiter = CallLimiter(CALL_INTERVAL_SECONDS)
    stored, failed = await _backfill_pass(db_path, api_key, sorted(tickers), limiter)
    if failed:
        logger.info("Backfill retrying %d tickers after %ds", len(failed), RETRY_DELAY_SECONDS)
        await asyncio.sleep(RETRY_DELAY_SECONDS)
        retry_stored, still_failed = await _backfill_pass(db_path, api_key, failed, limiter)
        stored += retry_stored
        if still_failed:
            logger.error("Backfill gave up on: %s", ", ".join(still_failed))
    logger.info("Backfill finished: %d minute samples across %d tickers", stored, len(tickers))
    return stored
