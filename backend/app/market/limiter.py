"""Shared call pacing for rate-limited market data APIs."""

from __future__ import annotations

import asyncio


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
