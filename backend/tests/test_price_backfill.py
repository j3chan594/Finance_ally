"""Tests for the Twelve Data 1-minute backfill. No test makes a network call."""

from datetime import UTC, datetime

import pytest

from app import price_backfill
from app.db import init_db, session
from app.price_backfill import exchange_time_to_epoch, fetch_minute_bars, store_bars


def _utc(*args) -> float:
    return datetime(*args, tzinfo=UTC).timestamp()


def test_winter_new_york_time_converts_to_utc():
    # December is EST (UTC-5): 15:59 New York is 20:59 UTC.
    assert exchange_time_to_epoch("2026-12-15 15:59:00") == _utc(2026, 12, 15, 20, 59)


def test_summer_new_york_time_converts_to_utc():
    # July is EDT (UTC-4): 09:30 New York is 13:30 UTC.
    assert exchange_time_to_epoch("2026-07-15 09:30:00") == _utc(2026, 7, 15, 13, 30)


def test_fetch_keeps_only_bars_inside_the_window(monkeypatch):
    now = _utc(2026, 12, 15, 21, 0)
    payload = {
        "status": "ok",
        "values": [
            {"datetime": "2026-12-15 15:59:00", "close": "327.63"},  # 20:59 UTC, inside
            {"datetime": "2026-12-14 09:00:00", "close": "330.00"},  # over 24h old
        ],
    }
    monkeypatch.setattr(price_backfill, "_get_json", lambda url: payload)

    bars = fetch_minute_bars("key", "AAPL", now)

    assert bars == [(_utc(2026, 12, 15, 20, 59), 327.63)]


def test_fetch_raises_on_twelve_data_error(monkeypatch):
    monkeypatch.setattr(
        price_backfill, "_get_json", lambda url: {"status": "error", "message": "bad symbol"}
    )
    with pytest.raises(ValueError, match="bad symbol"):
        fetch_minute_bars("key", "ZZZZ", _utc(2026, 12, 15, 21, 0))


def test_store_writes_utc_minute_keys(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    bars = [(_utc(2026, 12, 15, 20, 59) + 5, 327.63)]  # seconds inside the minute

    assert store_bars(db_path, "AAPL", bars) == 1

    with session(db_path) as conn:
        row = conn.execute("SELECT minute, price FROM price_samples WHERE ticker = 'AAPL'").fetchone()
    assert row["minute"] == "2026-12-15T20:59:00Z"
    assert row["price"] == 327.63


async def test_backfill_visits_every_ticker_and_stores_bars(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    monkeypatch.setattr(price_backfill, "CALL_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(price_backfill, "RETRY_DELAY_SECONDS", 0)
    calls: list[str] = []

    def fake_fetch(api_key, ticker, now):
        calls.append(ticker)
        if ticker == "BAD":
            raise ValueError("no such symbol")
        return [(_utc(2026, 12, 15, 20, 59), 100.0)]

    monkeypatch.setattr(price_backfill, "fetch_minute_bars", fake_fetch)

    total = await price_backfill.backfill_history(db_path, "key", {"AAPL", "BAD", "MSFT"})

    # The failed ticker is retried once after the first pass; it never stops the others.
    assert calls == ["AAPL", "BAD", "MSFT", "BAD"]
    assert total == 2
