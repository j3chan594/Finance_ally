"""Tests for FinnhubDataSource with the HTTP call mocked out."""

import asyncio
import time

import pytest

from app.market.cache import PriceCache
from app.market.finnhub_client import FinnhubDataSource


def _source(cache: PriceCache, quotes: dict[str, float]) -> FinnhubDataSource:
    """Source whose quote lookups come from `quotes` (missing symbols return zero)."""
    source = FinnhubDataSource(api_key="test-key", price_cache=cache, min_call_interval=0)

    def fake_get_json(url: str):
        symbol = url.split("symbol=")[1].split("&")[0]
        price = quotes.get(symbol, 0.0)
        return {"c": price, "t": 1797368400 if price else 0}

    FinnhubDataSource._get_json = staticmethod(fake_get_json)
    return source


async def _wait_for(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return False


@pytest.fixture(autouse=True)
def restore_get_json():
    # Save the raw staticmethod object; reading it off the class would unwrap it.
    original = FinnhubDataSource.__dict__["_get_json"]
    yield
    FinnhubDataSource._get_json = original


@pytest.mark.asyncio
class TestFinnhubDataSource:
    async def test_add_ticker_writes_live_quote(self):
        cache = PriceCache()
        source = _source(cache, {"AAPL": 327.68})

        await source.add_ticker("aapl")

        assert "AAPL" in source.get_tickers()
        assert cache.get_price("AAPL") == 327.68
        assert cache.get("AAPL").timestamp == 1797368400.0

    async def test_add_ticker_rejects_unknown_symbol(self):
        cache = PriceCache()
        source = _source(cache, {})

        with pytest.raises(ValueError):
            await source.add_ticker("ZZZZ")
        assert "ZZZZ" not in source.get_tickers()
        assert cache.get_price("ZZZZ") is None

    async def test_poll_loop_rotates_through_all_tickers(self):
        cache = PriceCache()
        source = _source(cache, {"AAPL": 100.0, "MSFT": 200.0})
        await source.start(["AAPL", "MSFT"])
        try:
            assert await _wait_for(
                lambda: cache.get_price("AAPL") is not None and cache.get_price("MSFT") is not None
            )
        finally:
            await source.stop()

    async def test_failed_quote_is_skipped_not_fatal(self):
        cache = PriceCache()
        source = _source(cache, {"MSFT": 200.0})

        def boom(url: str):
            raise OSError("network down")

        original = FinnhubDataSource._get_json
        FinnhubDataSource._get_json = staticmethod(boom)
        try:
            price, ts = await source._fetch_quote("AAPL", raise_on_error=False)
        finally:
            FinnhubDataSource._get_json = original

        assert (price, ts) == (None, None)

    async def test_error_messages_hide_the_token(self):
        cache = PriceCache()
        source = FinnhubDataSource(api_key="secret-token", price_cache=cache, min_call_interval=0)

        def boom(url: str):
            raise OSError(f"failed calling {url}")

        FinnhubDataSource._get_json = staticmethod(boom)
        with pytest.raises(ValueError) as info:
            await source.add_ticker("AAPL")
        assert "secret-token" not in str(info.value)

    async def test_remove_ticker_clears_cache_and_queue(self):
        cache = PriceCache()
        source = _source(cache, {"AAPL": 100.0})
        await source.add_ticker("AAPL")

        await source.remove_ticker("AAPL")

        assert source.get_tickers() == []
        assert cache.get("AAPL") is None
        assert "AAPL" not in source._queue
