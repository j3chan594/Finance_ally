"""Tests for minute price samples and the 24-hour history route."""

import importlib

import pytest
from fastapi.testclient import TestClient

from app.db import init_db
from app.market import PriceCache
from app.price_history import (
    get_price_history,
    minute_key,
    prune_price_samples,
    record_minute_samples,
)

T0 = 1_800_000_000.0  # fixed epoch seconds for deterministic minute keys


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "samples.db"
    init_db(path)
    return path


def test_minute_key_is_utc_and_truncated():
    assert minute_key(T0 + 42) == minute_key(T0 + 1)
    assert minute_key(T0).endswith(":00Z")


def test_one_row_per_ticker_per_minute(db_path):
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    record_minute_samples(db_path, cache, {"AAPL"}, now=T0)
    cache.update("AAPL", 191.5)
    record_minute_samples(db_path, cache, {"AAPL"}, now=T0 + 20)  # same minute: overwrite

    samples = get_price_history(db_path, "AAPL", now=T0 + 30)
    assert len(samples) == 1
    assert samples[0]["price"] == 191.5


def test_only_tracked_tickers_are_recorded(db_path):
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 420.0)
    written = record_minute_samples(db_path, cache, {"AAPL"}, now=T0)

    assert written == 1
    assert get_price_history(db_path, "MSFT", now=T0) == []


def test_tickers_without_a_price_are_skipped(db_path):
    cache = PriceCache()
    written = record_minute_samples(db_path, cache, {"AAPL"}, now=T0)
    assert written == 0


def test_history_is_ordered_by_time(db_path):
    cache = PriceCache()
    for i, price in enumerate([10.0, 11.0, 12.0]):
        cache.update("AAPL", price)
        record_minute_samples(db_path, cache, {"AAPL"}, now=T0 + i * 60)

    prices = [s["price"] for s in get_price_history(db_path, "AAPL", now=T0 + 200)]
    assert prices == [10.0, 11.0, 12.0]


def test_prune_removes_samples_older_than_24_hours(db_path):
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    record_minute_samples(db_path, cache, {"AAPL"}, now=T0)
    record_minute_samples(db_path, cache, {"AAPL"}, now=T0 + 25 * 3600)

    removed = prune_price_samples(db_path, now=T0 + 25 * 3600)

    assert removed == 1
    remaining = get_price_history(db_path, "AAPL", now=T0 + 25 * 3600)
    assert len(remaining) == 1


def test_history_route_returns_samples(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "route.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path / "nostatic"))
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    import app.main as main

    importlib.reload(main)
    with TestClient(main.create_app()) as client:
        # The first tick has run by now, so AAPL has a cached price to sample.
        record = client.app.state
        record_minute_samples(record.db_path, record.price_cache, {"AAPL"})
        body = client.get("/api/prices/history", params={"ticker": "aapl"}).json()

    assert body["ticker"] == "AAPL"
    assert len(body["samples"]) >= 1
    assert set(body["samples"][0]) == {"time", "price"}


def test_history_route_rejects_bad_ticker(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "bad.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path / "nostatic"))
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    import app.main as main

    importlib.reload(main)
    with TestClient(main.create_app()) as client:
        r = client.get("/api/prices/history", params={"ticker": "bad ticker!"})
    assert r.status_code == 400
