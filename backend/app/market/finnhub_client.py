"""Finnhub live quotes for the price cache.

Polls GET /api/v1/quote one ticker at a time, round-robin across all tracked tickers.
The free plan allows 60 calls per minute, so calls are spaced 1.1s apart. With 12
tickers, each one refreshes about every 13 seconds.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request
from collections import deque
from typing import Any

from .cache import PriceCache
from .interface import MarketDataSource
from .limiter import CallLimiter

logger = logging.getLogger(__name__)

QUOTE_URL = "https://finnhub.io/api/v1/quote"
MIN_CALL_INTERVAL_SECONDS = 1.1  # under 60 calls per minute
IDLE_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 10


def _normalize(ticker: str) -> str:
    return ticker.upper().strip()


class FinnhubDataSource(MarketDataSource):
    """Live prices from Finnhub quotes, written straight into the cache."""

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        min_call_interval: float = MIN_CALL_INTERVAL_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._cache = price_cache
        self._limiter = CallLimiter(min_call_interval)
        self._tickers: list[str] = []
        self._queue: deque[str] = deque()  # round-robin order
        self._task: asyncio.Task | None = None

    async def start(self, tickers: list[str]) -> None:
        self._tickers = [_normalize(t) for t in tickers]
        self._queue = deque(self._tickers)
        self._task = asyncio.create_task(self._poll_loop(), name="finnhub-poller")
        logger.info("Finnhub source started: %d tickers", len(self._tickers))

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        logger.info("Finnhub source stopped")

    async def add_ticker(self, ticker: str) -> None:
        ticker = _normalize(ticker)
        if ticker in self._tickers:
            return
        # Validate now: Finnhub returns zeros for unknown symbols.
        price, ts = await self._fetch_quote(ticker, raise_on_error=True)
        if price is None:
            raise ValueError(f"Unknown ticker {ticker}")
        self._tickers.append(ticker)
        self._queue.append(ticker)
        self._cache.update(ticker=ticker, price=price, timestamp=ts)
        logger.info("Finnhub: added ticker %s at %.2f", ticker, price)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = _normalize(ticker)
        self._tickers = [t for t in self._tickers if t != ticker]
        self._queue = deque(t for t in self._queue if t != ticker)
        self._cache.remove(ticker)
        logger.info("Finnhub: removed ticker %s", ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    async def _poll_loop(self) -> None:
        while True:
            if not self._queue:
                await asyncio.sleep(IDLE_SECONDS)
                continue
            ticker = self._queue.popleft()
            if ticker not in self._tickers:
                continue
            self._queue.append(ticker)  # rotate to the back before the call
            price, ts = await self._fetch_quote(ticker, raise_on_error=False)
            if price is not None:
                self._cache.update(ticker=ticker, price=price, timestamp=ts)

    async def _fetch_quote(
        self, ticker: str, raise_on_error: bool
    ) -> tuple[float | None, float | None]:
        """Return (price, unix seconds) for a ticker, or (None, None) if unavailable."""
        await self._limiter.wait()
        query = urllib.parse.urlencode({"symbol": ticker, "token": self._api_key})
        try:
            payload = await asyncio.to_thread(self._get_json, f"{QUOTE_URL}?{query}")
        except Exception as exc:
            if raise_on_error:
                raise ValueError(f"Finnhub lookup failed for {ticker}: {_redact(exc, self._api_key)}") from exc
            logger.error("Finnhub quote failed for %s: %s", ticker, _redact(exc, self._api_key))
            return None, None

        price = payload.get("c") if isinstance(payload, dict) else None
        if not isinstance(price, (int, float)) or price <= 0:
            return None, None
        ts = payload.get("t")
        return float(price), float(ts) if isinstance(ts, (int, float)) and ts > 0 else None

    @staticmethod
    def _get_json(url: str) -> Any:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))


def _redact(exc: Exception, secret: str) -> str:
    """Keep the API token out of log lines and error messages."""
    return str(exc).replace(secret, "***")
