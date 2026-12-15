"""Pytest configuration and fixtures."""

import pytest


@pytest.fixture(autouse=True)
def isolate_market_keys(monkeypatch):
    """Keep real API keys from .env out of tests: loading .env would otherwise pick a live source."""
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)


@pytest.fixture
def event_loop_policy():
    """Use the default event loop policy for all async tests."""
    import asyncio

    return asyncio.DefaultEventLoopPolicy()
