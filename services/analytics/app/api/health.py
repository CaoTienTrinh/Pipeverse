from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from app.contracts.models import (
    ComponentCheck,
    ComponentHealthStatus,
    HealthCheckResponse,
)
from app.core.config import Settings, get_settings
from app.core.duckdb_client import check_duckdb_health
from app.core.redis_pool import ensure_arq_pool
from app.core.security import require_internal_signature
from app.core.storage import ObjectStorageClient

router = APIRouter(prefix="/internal", tags=["health"])


@router.get("/health", response_model=HealthCheckResponse)
async def internal_health(
    request: Request,
    _: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> HealthCheckResponse:
    checks: dict[str, ComponentCheck] = {}

    # 1. Redis / Arq pool
    start = time.perf_counter()
    arq_pool = await ensure_arq_pool(request.app)
    if arq_pool is None:
        checks["redis"] = ComponentCheck(
            status="degraded",
            latency_ms=0.0,
            detail="Arq Redis pool not connected",
        )
    else:
        try:
            pong = await arq_pool.ping()
            checks["redis"] = ComponentCheck(
                status="ok" if pong else "degraded",
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
            )
        except Exception as exc:  # noqa: BLE001
            checks["redis"] = ComponentCheck(
                status="error",
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                detail=str(exc)[:200],
            )

    # 2. DuckDB read-only sandbox check
    checks["duckdb"] = check_duckdb_health()

    # 3. Object Storage (MinIO / S3)
    storage: ObjectStorageClient | None = getattr(request.app.state, "storage_client", None)
    if storage is None:
        storage = ObjectStorageClient(settings)
    checks["storage"] = await storage.check_health()

    statuses = [c.status for c in checks.values()]
    overall: ComponentHealthStatus = "ok"
    if "error" in statuses:
        overall = "error"
    elif "degraded" in statuses:
        overall = "degraded"

    return HealthCheckResponse(
        status=overall,
        service="pipeverse-analytics",
        version="0.1.0",
        timestamp=datetime.now(UTC),
        checks=checks,
    )
