"""FastAPI application: API routes, SSE price stream, and static frontend serving."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import portfolio as portfolio_service
from . import price_backfill, price_history
from .config import load_settings
from .db import connect, init_db
from .errors import AppError
from .llm import warm_llm_client
from .market import PriceCache, create_market_data_source
from .routes import error_body, router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("finally")

SNAPSHOT_INTERVAL_SECONDS = 30
PRUNE_INTERVAL_SECONDS = 3600
SAMPLE_INTERVAL_SECONDS = 60


def _load_tracked(db_path: Path) -> set[str]:
    conn = connect(db_path)
    try:
        watch = {r["ticker"] for r in conn.execute("SELECT ticker FROM watchlist")}
        held = {r["ticker"] for r in conn.execute("SELECT ticker FROM positions")}
    finally:
        conn.close()
    return watch | held


async def _sample_loop(app: FastAPI) -> None:
    """Write one price per tracked ticker every minute; prune samples older than 24h hourly."""
    st = app.state
    minutes_since_prune = 0
    while True:
        await asyncio.sleep(SAMPLE_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(
                price_history.record_minute_samples, st.db_path, st.price_cache, set(st.tracked)
            )
            minutes_since_prune += 1
            if minutes_since_prune >= 60:
                minutes_since_prune = 0
                await asyncio.to_thread(price_history.prune_price_samples, st.db_path)
        except Exception:
            logger.exception("Price sample task failed; will retry")


async def _snapshot_loop(app: FastAPI) -> None:
    """Record portfolio value every 30s and prune old rows hourly."""
    st = app.state
    elapsed_since_prune = 0
    while True:
        await asyncio.sleep(SNAPSHOT_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(portfolio_service.record_snapshot, st.db_path, st.price_cache)
            elapsed_since_prune += SNAPSHOT_INTERVAL_SECONDS
            if elapsed_since_prune >= PRUNE_INTERVAL_SECONDS:
                elapsed_since_prune = 0
                await asyncio.to_thread(portfolio_service.prune_snapshots, st.db_path)
        except Exception:
            logger.exception("Snapshot task failed; will retry")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    init_db(settings.db_path)

    if not settings.llm_mock:
        await asyncio.to_thread(warm_llm_client)

    cache = PriceCache()
    source = create_market_data_source(cache)
    tracked = _load_tracked(settings.db_path)
    await source.start(sorted(tracked))

    app.state.settings = settings
    app.state.db_path = settings.db_path
    app.state.price_cache = cache
    app.state.market_source = source
    app.state.tracked = tracked

    await asyncio.to_thread(portfolio_service.record_snapshot, settings.db_path, cache)
    snapshot_task = asyncio.create_task(_snapshot_loop(app))
    sample_task = asyncio.create_task(_sample_loop(app))
    backfill_task = None
    if settings.twelvedata_api_key:
        backfill_task = asyncio.create_task(
            price_backfill.backfill_history(settings.db_path, settings.twelvedata_api_key, set(tracked))
        )
    logger.info("FinAlly started. DB at %s", settings.db_path)

    try:
        yield
    finally:
        tasks = [snapshot_task, sample_task] + ([backfill_task] if backfill_task else [])
        for task in tasks:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await source.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="FinAlly", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=error_body(exc))

    app.include_router(router)

    static_dir = load_settings().static_dir
    if static_dir.is_dir() and (static_dir / "index.html").exists():
        app.mount("/", _SPAStaticFiles(directory=static_dir, html=True), name="frontend")
    else:
        logger.warning("Frontend build not found at %s; API only", static_dir)

    return app


class _SPAStaticFiles(StaticFiles):
    """Serve the Next.js export; unknown paths fall back to index.html."""

    async def get_response(self, path: str, scope):  # type: ignore[override]
        from starlette.exceptions import HTTPException

        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code == 404:
                return FileResponse(Path(self.directory) / "index.html")
            raise


app = create_app()
