from __future__ import annotations

import logging
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from fastapi import FastAPI

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def ensure_arq_pool(app: FastAPI) -> ArqRedis | Any | None:
    pool = getattr(app.state, "arq_pool", None)
    if pool is not None:
        return pool

    settings = get_settings()
    try:
        pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        app.state.arq_pool = pool
        logger.info("Lazily connected to Redis Arq pool (%s)", settings.redis_url)
        return pool
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis still unavailable (%s)", exc)
        return None
