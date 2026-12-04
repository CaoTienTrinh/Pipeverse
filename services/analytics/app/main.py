from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI

from app.api.analysis import router as analysis_router
from app.api.ask import router as ask_router
from app.api.business import router as business_router
from app.api.catalog import router as catalog_router
from app.api.charts import router as charts_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.packs import router as packs_router
from app.api.query import router as query_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.storage import ObjectStorageClient

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)

    app.state.storage_client = ObjectStorageClient(settings)
    app.state.arq_pool = None
    try:
        app.state.arq_pool = await create_pool(
            RedisSettings.from_dsn(settings.redis_url),
        )
        logger.info("Connected to Redis Arq pool (%s)", settings.redis_url)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis unavailable at startup (%s); health will report degraded", exc)

    try:
        yield
    finally:
        pool = getattr(app.state, "arq_pool", None)
        if pool is not None:
            await pool.aclose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Pipeverse Analytics Internal Service",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health_router)
    app.include_router(jobs_router)
    app.include_router(packs_router)
    app.include_router(query_router)
    app.include_router(charts_router)
    app.include_router(business_router)
    app.include_router(analysis_router)
    app.include_router(catalog_router)
    app.include_router(ask_router)
    return app


app = create_app()
