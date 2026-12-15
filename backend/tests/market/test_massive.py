"""Tests for MassiveDataSource: previous-close seeding with simulated ticks (mocked client)."""

import asyncio
import time
from unittest.mock import MagicMock

import pytest

from app.market.cache import PriceCache
from app.market.massive_client import CallLimiter, MassiveDataSource
from app.market.simulator import GBMSimulator


def _bar(close: float) -> MagicMock:
    bar = MagicMock()
    bar.close = close
    bar.timestamp = 1707580800000
    return bar


def _client(closes: dict[str, float]) -> MagicMock:
    client = MagicMock()
    client.get_previous_close_agg.side_effect = lambda t: [_bar(closes[t])] if t in closes else []
    return client


def _source(cache: PriceCache, client: MagicMock) -> MassiveDataSource:
    source = MassiveDataSource(
        api_key="test-key", price_cache=cache, min_call_interval=0, tick_interval=0.01
    )
    source._client = client
    source._sim = GBMSimulator(tickers=[])
    return source


async def _wait_for(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


@pytest.mark.asyncio
class TestMassiveDataSource:
    async def test_add_ticker_starts_at_previous_close(self):
        cache = PriceCache()
        source = _source(cache, _client({"AAPL": 190.50}))

        await source.add_ticker("aapl")

        assert "AAPL" in source.get_tickers()
        assert cache.get_price("AAPL") == 190.50

    async def test_add_ticker_rejects_unknown_symbol(self):
        cache = PriceCache()
        source = _source(cache, _client({}))

        with pytest.raises(ValueError):
            await source.add_ticker("ZZZZ")
        assert "ZZZZ" not in source.get_tickers()
        assert cache.get_price("ZZZZ") is None

    async def test_simulated_ticks_stay_near_the_close(self):
        cache = PriceCache()
        source = _source(cache, _client({"AAPL": 100.0}))
        await source.add_ticker("AAPL")
        source._sim._event_prob = 0.0  # no random 2-5% shocks, so the test is deterministic

        for _ in range(2000):
            source._sim.step()

        # 2000 half-second ticks is about 17 minutes of diffusion: well under 1%.
        assert abs(source._sim.get_price("AAPL") - 100.0) / 100.0 < 0.02

    async def test_tick_loop_writes_simulated_prices_to_cache(self):
        cache = PriceCache()
        source = _source(cache, _client({"AAPL": 100.0}))
        await source.add_ticker("AAPL")
        source._tasks = [asyncio.create_task(source._tick_loop())]
        try:
            version_before = cache.version
            assert await _wait_for(lambda: cache.version > version_before)
        finally:
            await source.stop()

    async def test_start_seeds_queue_and_skips_unknown(self, monkeypatch):
        cache = PriceCache()
        client = _client({"AAPL": 150.0})
        monkeypatch.setattr("app.market.massive_client.RESTClient", lambda api_key: client)
        source = MassiveDataSource(
            api_key="test-key", price_cache=cache, min_call_interval=0, tick_interval=0.01
        )
        await source.start(["AAPL", "ZZZZ"])
        try:
            assert await _wait_for(lambda: cache.get_price("AAPL") is not None)
            assert cache.get_price("ZZZZ") is None
            assert "ZZZZ" in source.get_tickers()  # still tracked, retried later
        finally:
            await source.stop()

    async def test_remove_ticker_clears_simulator_and_cache(self):
        cache = PriceCache()
        source = _source(cache, _client({"AAPL": 190.0}))
        await source.add_ticker("AAPL")

        await source.remove_ticker("AAPL")

        assert source.get_tickers() == []
        assert cache.get("AAPL") is None
        assert "AAPL" not in source._sim.get_tickers()

    async def test_get_tickers_returns_copy(self):
        source = _source(PriceCache(), _client({"AAPL": 190.0}))
        await source.add_ticker("AAPL")
        tickers = source.get_tickers()
        tickers.append("MSFT")
        assert source.get_tickers() == ["AAPL"]


@pytest.mark.asyncio
async def test_call_limiter_spaces_calls():
    limiter = CallLimiter(min_interval=0.1)
    start = time.monotonic()
    await limiter.wait()
    await limiter.wait()
    await limiter.wait()
    assert time.monotonic() - start >= 0.2
