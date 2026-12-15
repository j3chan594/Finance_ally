"""API route tests against a fresh temporary database in mock LLM mode."""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path / "nostatic"))
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
    import app.main as main

    importlib.reload(main)
    with TestClient(main.create_app()) as c:
        yield c


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_fresh_state_has_default_watchlist_and_cash(client):
    watch = client.get("/api/watchlist").json()["watchlist"]
    assert [w["ticker"] for w in watch] == [
        "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX", "QUBT", "NBTX",
    ]
    portfolio = client.get("/api/portfolio").json()
    assert portfolio["cash_balance"] == 10000.0
    assert portfolio["positions"] == []
    assert portfolio["total_value"] == 10000.0


def test_buy_then_sell_round_trip(client):
    buy = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 10, "side": "buy"})
    assert buy.status_code == 200
    body = buy.json()
    assert body["trade"]["ticker"] == "AAPL"
    assert body["position"]["quantity"] == 10
    assert body["cash_balance"] == pytest.approx(10000 - 10 * body["trade"]["price"], abs=0.01)

    sell = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 10, "side": "sell"})
    assert sell.status_code == 200
    portfolio = client.get("/api/portfolio").json()
    assert portfolio["positions"] == []


def test_weighted_average_cost_on_second_buy(client):
    first = client.post("/api/portfolio/trade", json={"ticker": "MSFT", "quantity": 2, "side": "buy"}).json()
    second = client.post("/api/portfolio/trade", json={"ticker": "MSFT", "quantity": 3, "side": "buy"}).json()
    expected_avg = (2 * first["trade"]["price"] + 3 * second["trade"]["price"]) / 5
    pos = client.get("/api/portfolio").json()["positions"][0]
    assert pos["quantity"] == 5
    assert pos["avg_cost"] == pytest.approx(expected_avg, abs=1e-3)


def test_insufficient_cash_is_rejected(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "NVDA", "quantity": 100000, "side": "buy"})
    assert r.status_code == 400
    assert r.json()["error"] == "insufficient_cash"


def test_selling_more_than_owned_is_rejected(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "sell"})
    assert r.status_code == 400
    assert r.json()["error"] == "insufficient_shares"


def test_invalid_quantity_is_rejected(client):
    for qty in (0, -1, 1.23456):
        r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": qty, "side": "buy"})
        assert r.status_code == 400
        assert r.json()["error"] == "invalid_quantity"


def test_trade_on_untracked_ticker_is_rejected(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "ZZZZ", "quantity": 1, "side": "buy"})
    assert r.status_code == 400
    assert r.json()["error"] == "unknown_ticker"


def test_watchlist_add_duplicate_and_remove(client):
    added = client.post("/api/watchlist", json={"ticker": "pypl"})
    assert added.status_code == 201
    assert added.json()["ticker"] == "PYPL"

    dup = client.post("/api/watchlist", json={"ticker": "PYPL"})
    assert dup.status_code == 409
    assert dup.json()["error"] == "already_exists"

    removed = client.delete("/api/watchlist/PYPL")
    assert removed.status_code == 200
    missing = client.delete("/api/watchlist/PYPL")
    assert missing.status_code == 404


def test_chat_mock_executes_trade_and_stores_history(client):
    reply = client.post("/api/chat", json={"message": "please buy 10 AAPL"}).json()
    assert reply["message"]
    assert reply["trades"][0]["status"] == "executed"
    assert reply["trades"][0]["ticker"] == "AAPL"

    history = client.get("/api/chat/history").json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["actions"]["trades"][0]["status"] == "executed"
    assert client.get("/api/portfolio").json()["positions"][0]["ticker"] == "AAPL"


def test_chat_plain_message_has_no_actions(client):
    reply = client.post("/api/chat", json={"message": "how am I doing?"}).json()
    assert reply["trades"] == []
    assert reply["watchlist_changes"] == []


def test_chat_empty_message_rejected(client):
    r = client.post("/api/chat", json={"message": "   "})
    assert r.status_code == 400


def test_history_has_startup_snapshot(client):
    snaps = client.get("/api/portfolio/history").json()["snapshots"]
    assert len(snaps) >= 1
    assert snaps[0]["total_value"] == 10000.0


def test_trade_records_snapshot(client):
    before = len(client.get("/api/portfolio/history").json()["snapshots"])
    client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 1, "side": "buy"})
    after = len(client.get("/api/portfolio/history").json()["snapshots"])
    assert after == before + 1


def test_stream_endpoint_is_registered(client):
    paths = {r.path for r in client.app.routes}
    assert "/api/stream/prices" in paths

