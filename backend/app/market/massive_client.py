"""Massive (Polygon.io) client using previous-day closes.

The free plan does not include real-time snapshots or last trades, so this client
fetches each ticker's previous-day close instead. Closes change once per trading
day, so prices from this source hold steady until the next close is published.

Rate limit: the free tier allows 5 calls per minute, so calls are spaced 12.5s apart.
"""

from __future__ import annotations

import asyncio
import logging

from massive import RESTClient

from .cache import PriceCache
from .interface import MarketDataSource

logger = logging.getLogger(__name__)

MIN_CALL_INTERVAL_SECONDS = 12.5  # 5 calls per minute
IDLE_CHECK_SECONDS = 30.0  # how often the poller looks for tickers still missing a close


class MassiveDataSource(MarketDataSource):
    """MarketDataSource that seeds the price cache with previous-day closes."""

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        min_call_interval: float = MIN_CALL_INTERVAL_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._cache = price_cache
        self._min_call_interval = min_call_interval
        self._tickers: list[str] = []
        self._pending: set[str] = set()  # tickers still waiting for a previous close
        self._task: asyncio.Task | None = None
        self._client: RESTClient | None = None

    async def start(self, tickers: list[str]) -> None:
        self._client = RESTClient(api_key=self._api_key)
        self._tickers = [t.upper().strip() for t in tickers]
        self._pending = set(self._tickers)
        self._task = asyncio.create_task(self._poll_loop(), name="massive-poller")
        logger.info("Massive poller started: %d tickers (previous-day closes)", len(tickers))

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._client = None
        logger.info("Massive poller stopped")

    async def add_ticker(self, ticker: str) -> None:
        ticker = ticker.upper().strip()
        if ticker in self._tickers:
            return
        # Validate now so unknown symbols are rejected at add time.
        close = await self._fetch_close(ticker, raise_on_error=True)
        if close is None:
            raise ValueError(f"Unknown ticker {ticker}")
        self._tickers.append(ticker)
        logger.info("Massive: added ticker %s", ticker)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = ticker.upper().strip()
        self._tickers = [t for t in self._tickers if t != ticker]
        self._pending.discard(ticker)
        self._cache.remove(ticker)
        logger.info("Massive: removed ticker %s", ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    async def _poll_loop(self) -> None:
        """Fetch a close for each pending ticker, paced to the rate limit."""
        while True:
            if not self._pending:
                await asyncio.sleep(IDLE_CHECK_SECONDS)
                continue
            ticker = next(iter(self._pending))
            await self._poll_one(ticker)
            await asyncio.sleep(self._min_call_interval)

    async def _poll_one(self, ticker: str) -> None:
        if ticker not in self._tickers:
            self._pending.discard(ticker)
            return
        close = await self._fetch_close(ticker, raise_on_error=False)
        if close is not None:
            self._pending.discard(ticker)

    async def _fetch_close(self, ticker: str, raise_on_error: bool) -> float | None:
        """Return the previous close and write it to the cache, or None if unavailable."""
        if not self._client:
            return None
        try:
            # The SDK is synchronous; run it in a thread to keep the event loop free.
            bars = await asyncio.to_thread(self._client.get_previous_close_agg, ticker)
        except Exception as exc:
            if raise_on_error:
                raise ValueError(f"Massive lookup failed for {ticker}: {exc}") from exc
            logger.error("Massive previous-close fetch failed for %s: %s", ticker, exc)
            return None

        if not bars:
            return None
        bar = bars[0]
        timestamp = getattr(bar, "timestamp", None)
        self._cache.update(
            ticker=ticker,
            price=float(bar.close),
            timestamp=(timestamp / 1000.0) if timestamp else None,
        )
        return float(bar.close)
