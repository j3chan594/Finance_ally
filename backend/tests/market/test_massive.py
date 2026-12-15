"""Tests for MassiveDataSource (mocked previous-close client)."""

import asyncio
from unittest.mock import MagicMock

import pytest

from app.market.cache import PriceCache
from app.market.massive_client import MassiveDataSource


def _bar(close: float, timestamp_ms: int = 1707580800000) -> MagicMock:
    bar = MagicMock()
    bar.close = close
    bar.timestamp = timestamp_ms
    return bar


def _source(cache: PriceCache, client: MagicMock) -> MassiveDataSource:
    source = MassiveDataSource(api_key="test-key", price_cache=cache, min_call_interval=0)
    source._client = client
    return source


@pytest.mark.asyncio
class TestMassiveDataSource:
    async def test_fetch_seeds_cache_with_previous_close(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.return_value = [_bar(190.50)]
        source = _source(cache, client)

        close = await source._fetch_close("AAPL", raise_on_error=False)

        assert close == 190.50
        assert cache.get_price("AAPL") == 190.50

    async def test_timestamp_converted_to_seconds(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.return_value = [_bar(190.50, 1707580800000)]
        source = _source(cache, client)

        await source._fetch_close("AAPL", raise_on_error=False)

        assert cache.get("AAPL").timestamp == 1707580800.0

    async def test_empty_result_leaves_cache_empty(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.return_value = []
        source = _source(cache, client)

        assert await source._fetch_close("ZZZZ", raise_on_error=False) is None
        assert cache.get_price("ZZZZ") is None

    async def test_api_error_does_not_crash_poller(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.side_effect = Exception("network error")
        source = _source(cache, client)
        source._tickers = ["AAPL"]
        source._pending = {"AAPL"}

        await source._poll_one("AAPL")  # Should not raise

        assert cache.get_price("AAPL") is None
        assert "AAPL" in source._pending  # Still pending; retried next pass

    async def test_poll_loop_fetches_pending_tickers(self, monkeypatch):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.side_effect = lambda t: [_bar(100.0 if t == "AAPL" else 200.0)]
        monkeypatch.setattr("app.market.massive_client.RESTClient", lambda api_key: client)
        source = MassiveDataSource(api_key="test-key", price_cache=cache, min_call_interval=0)
        await source.start(["AAPL", "MSFT"])
        try:
            for _ in range(50):
                if not source._pending:
                    break
                await asyncio.sleep(0.01)
        finally:
            await source.stop()

        assert cache.get_price("AAPL") == 100.0
        assert cache.get_price("MSFT") == 200.0

    async def test_add_ticker_rejects_unknown_symbol(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.return_value = []
        source = _source(cache, client)

        with pytest.raises(ValueError):
            await source.add_ticker("ZZZZ")
        assert "ZZZZ" not in source.get_tickers()

    async def test_add_ticker_accepts_known_symbol(self):
        cache = PriceCache()
        client = MagicMock()
        client.get_previous_close_agg.return_value = [_bar(150.0)]
        source = _source(cache, client)

        await source.add_ticker("  aapl ")

        assert "AAPL" in source.get_tickers()
        assert cache.get_price("AAPL") == 150.0

    async def test_remove_ticker_clears_cache(self):
        cache = PriceCache()
        source = _source(cache, MagicMock())
        source._tickers = ["AAPL", "GOOGL"]
        cache.update("AAPL", 190.00)

        await source.remove_ticker("AAPL")

        assert source.get_tickers() == ["GOOGL"]
        assert cache.get("AAPL") is None

    async def test_get_tickers_returns_copy(self):
        source = _source(PriceCache(), MagicMock())
        source._tickers = ["AAPL"]
        tickers = source.get_tickers()
        tickers.append("MSFT")
        assert source.get_tickers() == ["AAPL"]
