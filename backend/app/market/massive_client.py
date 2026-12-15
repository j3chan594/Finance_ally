"""Massive (Polygon.io) market data: real previous-day closes seed the GBM simulator.

The free plan does not include real-time snapshots, so each ticker starts at its
real previous close from Massive. The simulator then moves the price every tick.
Starting levels are real; the movement after that is simulated.

Every Massive call goes through one shared limiter. The free tier allows 5 calls
per minute, so calls are at least 12.5s apart.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque

from massive import RESTClient

from .cache import PriceCache
from .interface import MarketDataSource
from .simulator import GBMSimulator

logger = logging.getLogger(__name__)

MIN_CALL_INTERVAL_SECONDS = 12.5  # 5 calls per minute
TICK_INTERVAL_SECONDS = 0.5
IDLE_SECONDS = 5.0


class CallLimiter:
    """Spaces calls at least `min_interval` seconds apart, across all callers."""

    def __init__(self, min_interval: float) -> None:
        self._min = min_interval
        self._lock = asyncio.Lock()
        self._last: float | None = None

    async def wait(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            if self._last is not None:
                delay = self._min - (loop.time() - self._last)
                if delay > 0:
                    await asyncio.sleep(delay)
            self._last = loop.time()


def _normalize(ticker: str) -> str:
    return ticker.upper().strip()


class MassiveDataSource(MarketDataSource):
    """Seeds each ticker from its Massive previous close, then simulates ticks."""

    def __init__(
        self,
        api_key: str,
        price_cache: PriceCache,
        min_call_interval: float = MIN_CALL_INTERVAL_SECONDS,
        tick_interval: float = TICK_INTERVAL_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._cache = price_cache
        self._limiter = CallLimiter(min_call_interval)
        self._tick_interval = tick_interval
        self._sim: GBMSimulator | None = None
        self._tickers: list[str] = []  # all tracked tickers, seeded or waiting
        self._seeded: set[str] = set()
        self._queue: deque[str] = deque()  # tickers still waiting for a previous close
        self._client: RESTClient | None = None
        self._tasks: list[asyncio.Task] = []

    async def start(self, tickers: list[str]) -> None:
        self._client = RESTClient(api_key=self._api_key)
        self._sim = GBMSimulator(tickers=[])
        self._tickers = [_normalize(t) for t in tickers]
        self._queue = deque(self._tickers)
        self._tasks = [
            asyncio.create_task(self._tick_loop(), name="massive-ticks"),
            asyncio.create_task(self._seed_loop(), name="massive-seed"),
        ]
        logger.info("Massive source started: %d tickers seeded from previous closes", len(tickers))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks = []
        self._client = None
        logger.info("Massive source stopped")

    async def add_ticker(self, ticker: str) -> None:
        ticker = _normalize(ticker)
        if ticker in self._tickers:
            return
        # Validate now (one paced call) so unknown symbols are rejected at add time.
        close = await self._fetch_close(ticker)
        self._seed(ticker, close)
        logger.info("Massive: added ticker %s at previous close %.2f", ticker, close)

    async def remove_ticker(self, ticker: str) -> None:
        ticker = _normalize(ticker)
        self._tickers = [t for t in self._tickers if t != ticker]
        self._seeded.discard(ticker)
        if self._sim:
            self._sim.remove_ticker(ticker)
        self._cache.remove(ticker)
        logger.info("Massive: removed ticker %s", ticker)

    def get_tickers(self) -> list[str]:
        return list(self._tickers)

    # --- Internal ---

    def _seed(self, ticker: str, close: float) -> None:
        if self._sim is None:
            raise RuntimeError("Massive source is not started")
        self._sim.add_ticker(ticker, price=close)
        self._seeded.add(ticker)
        if ticker not in self._tickers:
            self._tickers.append(ticker)
        self._cache.update(ticker=ticker, price=close)

    async def _tick_loop(self) -> None:
        """Step the simulator and write every price to the cache."""
        while True:
            try:
                if self._sim:
                    for ticker, price in self._sim.step().items():
                        self._cache.update(ticker=ticker, price=price)
            except Exception:
                logger.exception("Simulator step failed")
            await asyncio.sleep(self._tick_interval)

    async def _seed_loop(self) -> None:
        """Fetch previous closes for queued tickers, one paced call at a time."""
        while True:
            if not self._queue:
                await asyncio.sleep(IDLE_SECONDS)
                continue
            ticker = self._queue.popleft()
            if ticker not in self._tickers or ticker in self._seeded:
                continue
            try:
                close = await self._fetch_close(ticker)
                self._seed(ticker, close)
                logger.info("Seeded %s at previous close %.2f", ticker, close)
            except ValueError as exc:
                logger.warning("%s", exc)
                self._queue.append(ticker)  # retry after the others

    async def _fetch_close(self, ticker: str) -> float:
        """Return the previous close for a ticker. Raises ValueError if unavailable."""
        if self._client is None:
            raise ValueError("Massive source is not started")
        await self._limiter.wait()
        try:
            # The SDK is synchronous; run it in a thread so the event loop keeps ticking.
            bars = await asyncio.to_thread(self._client.get_previous_close_agg, ticker)
        except Exception as exc:
            raise ValueError(f"Massive lookup failed for {ticker}: {exc}") from exc
        if not bars:
            raise ValueError(f"No previous close for {ticker}")
        return float(bars[0].close)
