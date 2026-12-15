"""SSE streaming endpoint for live price updates."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .cache import PriceCache

logger = logging.getLogger(__name__)


def price_stream_response(request: Request, price_cache: PriceCache) -> StreamingResponse:
    """SSE response for GET /api/stream/prices.

    Emits one `price` event per ticker whose cache entry changed, for example:
        event: price
        data: {"ticker": "AAPL", "price": 191.23, ..., "direction": "up"}
    """
    return StreamingResponse(
        _generate_events(price_cache, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering if proxied
        },
    )


def create_stream_router(price_cache: PriceCache) -> APIRouter:
    """Router exposing GET /api/stream/prices bound to the given cache."""
    router = APIRouter(prefix="/api/stream", tags=["streaming"])

    @router.get("/prices")
    async def stream_prices(request: Request) -> StreamingResponse:
        return price_stream_response(request, price_cache)

    return router


async def _generate_events(
    price_cache: PriceCache,
    request: Request,
    interval: float = 0.5,
) -> AsyncGenerator[str, None]:
    """Yield a `price` event for each ticker whose cached update is newer than last sent."""
    # Tell the client to retry after 1 second if the connection drops
    yield "retry: 1000\n\n"

    last_version = -1
    last_sent: dict[str, float] = {}
    client_ip = request.client.host if request.client else "unknown"
    logger.info("SSE client connected: %s", client_ip)

    try:
        while True:
            if await request.is_disconnected():
                logger.info("SSE client disconnected: %s", client_ip)
                break

            current_version = price_cache.version
            if current_version != last_version:
                last_version = current_version
                prices = price_cache.get_all()
                for ticker in list(last_sent):
                    if ticker not in prices:
                        del last_sent[ticker]
                for ticker, update in prices.items():
                    if last_sent.get(ticker) == update.timestamp:
                        continue
                    last_sent[ticker] = update.timestamp
                    payload = json.dumps(update.to_dict())
                    yield f"event: price\ndata: {payload}\n\n"

            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        logger.info("SSE stream cancelled for: %s", client_ip)
