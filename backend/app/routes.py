"""REST routes for portfolio, watchlist, chat, and health."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from . import chat as chat_service
from . import portfolio as portfolio_service
from . import price_history
from . import watchlist as watchlist_service
from .errors import AppError
from .market.stream import price_stream_response

router = APIRouter(prefix="/api")


class TradeRequest(BaseModel):
    ticker: str
    quantity: float
    side: str


class WatchlistRequest(BaseModel):
    ticker: str


class ChatRequest(BaseModel):
    message: str


def _state(request: Request) -> Any:
    return request.app.state


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/stream/prices")
async def stream_prices(request: Request):
    return price_stream_response(request, request.app.state.price_cache)


@router.get("/portfolio")
def get_portfolio(request: Request) -> dict[str, Any]:
    st = _state(request)
    return portfolio_service.portfolio_snapshot(st.db_path, st.price_cache)


@router.post("/portfolio/trade")
def post_trade(body: TradeRequest, request: Request) -> dict[str, Any]:
    st = _state(request)
    return portfolio_service.execute_trade(
        st.db_path, st.price_cache, st.tracked, body.ticker, body.side, body.quantity
    )


@router.get("/portfolio/history")
def get_history(request: Request) -> dict[str, Any]:
    return {"snapshots": portfolio_service.get_history(_state(request).db_path)}


@router.get("/watchlist")
def get_watchlist(request: Request) -> dict[str, Any]:
    st = _state(request)
    return {"watchlist": watchlist_service.list_watchlist(st.db_path, st.price_cache)}


@router.post("/watchlist", status_code=201)
async def post_watchlist(body: WatchlistRequest, request: Request) -> dict[str, Any]:
    st = _state(request)
    result = await watchlist_service.add_to_watchlist(st.db_path, st.market_source, body.ticker)
    st.tracked.add(result["ticker"])
    return result


@router.delete("/watchlist/{ticker}")
async def delete_watchlist(ticker: str, request: Request) -> dict[str, Any]:
    st = _state(request)
    result = await watchlist_service.remove_from_watchlist(
        st.db_path, st.market_source, ticker
    )
    st.tracked.discard(result["ticker"])
    return result


@router.post("/chat")
async def post_chat(body: ChatRequest, request: Request) -> dict[str, Any]:
    st = _state(request)
    return await chat_service.handle_chat(
        st.settings,
        st.db_path,
        st.price_cache,
        st.market_source,
        st.tracked,
        body.message,
    )


@router.get("/prices/history")
def get_price_history(ticker: str, request: Request) -> dict[str, Any]:
    """Minute samples for one ticker over the last 24 hours."""
    symbol = portfolio_service.normalize_ticker(ticker)
    return {
        "ticker": symbol,
        "samples": price_history.get_price_history(_state(request).db_path, symbol),
    }


@router.get("/chat/history")
def get_chat_history(request: Request) -> dict[str, Any]:
    return {"messages": chat_service.load_chat_history(_state(request).db_path)}


@router.post("/chat/trades/{trade_id}/confirm")
def post_confirm_trade(trade_id: str, request: Request) -> dict[str, Any]:
    st = _state(request)
    return chat_service.confirm_pending_trade(st.db_path, st.price_cache, st.tracked, trade_id)


@router.post("/chat/trades/{trade_id}/reject")
def post_reject_trade(trade_id: str, request: Request) -> dict[str, Any]:
    return chat_service.reject_pending_trade(_state(request).db_path, trade_id)


def error_body(exc: AppError) -> dict[str, str]:
    return {"error": exc.code, "detail": exc.detail}
