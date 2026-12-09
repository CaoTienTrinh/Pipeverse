from __future__ import annotations

import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

import duckdb
import httpx
import numpy as np
import polars as pl
from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from src.api.logistics import router as logistics_router
from src.api.quality import router as quality_router
from src.config import get_settings
from src.crawlers import CrawlMode, OpenMeteoMode, RawBatchWriter
from src.flows.external_pipeline import (
    crawl_open_meteo_flow,
    crawl_openstreetmap_flow,
    replay_external_batch_flow,
)
from src.flows.lade_pipeline import ingest_lade_to_minio_flow
from src.flows.medallion_pipeline import build_logistics_medallion_flow
from src.flows.sync_pipeline import (
    LADE_GROUP_FILES,
    sync_file_to_lakehouse_flow,
    sync_lade_batch_flow,
)
from src.storage import MinioStorageClient
from src.warehouse import DuckDBWarehouse

app = FastAPI(
    title="Pipeverse Data Engineer — Webhook & Fast Query API",
    version="0.1.0",
)
app.include_router(logistics_router)
app.include_router(quality_router)

_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|COPY|ATTACH|DETACH|EXPORT|IMPORT|PRAGMA)\b",
    re.IGNORECASE,
)


class IngestWebhookPayload(BaseModel):
    source_file: str = Field(
        ...,
        description="Relative path inside LaDe/, e.g. 'delivery/delivery_jl.csv' or 'road-network/roads.csv'",
    )
    target_layer: str = Field(default="bronze", pattern="^[a-zA-Z0-9_/-]+$")
    limit_rows: int | None = Field(default=50_000, ge=1, le=5_000_000)
    run_async: bool = Field(
        default=True,
        description="True = trigger Prefect flow in background immediately; False = wait for result",
    )


class SqlQueryRequest(BaseModel):
    object_key: str = Field(
        ...,
        description="Parquet object key in MinIO, e.g. 'bronze/delivery_jl.parquet'",
    )
    sql: str = Field(
        default="SELECT * FROM data LIMIT 20",
        description="Read-only DuckDB SQL query against table name `data`",
    )
    max_rows: int = Field(default=200, ge=1, le=5000)


class WarehouseSqlRequest(BaseModel):
    sql: str = Field(
        default="SELECT * FROM meta.ingestion_runs ORDER BY ingested_at DESC LIMIT 20",
        description="Read-only DuckDB SQL query against persistent warehouse.duckdb",
    )
    max_rows: int = Field(default=200, ge=1, le=5000)


class SyncFileWebhookRequest(BaseModel):
    source_file: str = Field(
        ...,
        description="Relative path inside LaDe/, e.g. 'road-network/roads.csv' or 'data_with_trajectory_20s/delivery_five_cities.pkl.xz'",
    )
    dataset_group: str = Field(default="lade", pattern="^[a-zA-Z0-9_/-]+$")
    store_raw: bool = Field(default=False)
    sync_duckdb: bool = Field(default=True)
    upload_minio: bool = Field(default=True)
    limit_rows: int | None = Field(default=50_000, ge=1, le=5_000_000)
    allow_large_pickle: bool = Field(default=False)
    run_async: bool = Field(default=False)


class SyncLadeBatchRequest(BaseModel):
    groups: list[str] = Field(
        default=["delivery", "road_network"],
        description=f"Available groups: {list(LADE_GROUP_FILES.keys())}",
    )
    limit_rows: int | None = Field(default=50_000, ge=1, le=5_000_000)
    store_raw: bool = Field(default=False)
    sync_duckdb: bool = Field(default=True)
    upload_minio: bool = Field(default=True)
    allow_large_pickle: bool = Field(default=False)
    run_async: bool = Field(default=True)


class BuildMedallionRequest(BaseModel):
    limit_rows: int | None = Field(default=100_000, ge=1, le=15_000_000)
    run_bronze_sync: bool = Field(default=True)
    upload_minio: bool = Field(default=True)
    groups: list[str] = Field(default=["delivery", "pickup"])
    run_async: bool = Field(default=False)


class CrawlOsmRequest(BaseModel):
    cities: list[str] = Field(
        default=["yt"],
        description="LaDe city codes to crawl: jl, yt, sh, hz, cq",
    )
    mode: CrawlMode = Field(
        default="sample",
        description="'sample' = fast small bbox MVP; 'full' = tiled full bbox",
    )
    tile_deg: float | None = Field(default=None, gt=0.01, le=2.0)
    resume_batch_id: str | None = Field(
        default=None,
        description="Optional existing batch_id to resume unfinished tiles",
    )
    upload_minio: bool = Field(default=True)
    sync_duckdb: bool = Field(default=True)
    run_async: bool = Field(default=False)


class CrawlOpenMeteoRequest(BaseModel):
    cities: list[str] = Field(
        default=["jl", "yt", "sh", "hz", "cq"],
        description="LaDe city codes to crawl: jl, yt, sh, hz, cq",
    )
    mode: OpenMeteoMode = Field(
        default="archive",
        description="'archive' = historical weather; 'forecast' = recent + forecast",
    )
    start_date: str | None = Field(default=None, description="YYYY-MM-DD (archive mode)")
    end_date: str | None = Field(default=None, description="YYYY-MM-DD (archive mode)")
    past_days: int | None = Field(default=None, ge=0, le=92, description="Forecast mode")
    forecast_days: int | None = Field(default=None, ge=1, le=16, description="Forecast mode")
    resume_batch_id: str | None = Field(default=None)
    upload_minio: bool = Field(default=True)
    sync_duckdb: bool = Field(default=True)
    run_async: bool = Field(default=False)


class ReplayExternalBatchRequest(BaseModel):
    source_name: Literal["openstreetmap", "open_meteo"]
    batch_id: str = Field(..., min_length=3)
    upload_minio: bool = Field(default=True)
    sync_duckdb: bool = Field(default=True)
    run_async: bool = Field(default=False)


@app.get("/health")
async def health() -> dict[str, Any]:
    settings = get_settings()
    minio_ok = False
    minio_detail = "ok"
    try:
        minio_ok = MinioStorageClient(settings).ping()
    except Exception as exc:  # noqa: BLE001
        minio_detail = str(exc)[:180]

    prefect_ok = False
    prefect_detail = "ok"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{settings.prefect_api_url.rstrip('/')}/health")
            prefect_ok = resp.status_code == 200
            if not prefect_ok:
                prefect_detail = f"HTTP {resp.status_code}"
    except Exception as exc:  # noqa: BLE001
        prefect_detail = str(exc)[:180]

    return {
        "status": "ok" if (minio_ok and prefect_ok) else "degraded",
        "minio": {"ok": minio_ok, "endpoint": settings.minio_endpoint, "detail": minio_detail},
        "prefect": {
            "ok": prefect_ok,
            "api_url": settings.prefect_api_url,
            "detail": prefect_detail,
        },
    }


@app.post("/webhooks/ingest", status_code=status.HTTP_202_ACCEPTED)
async def webhook_ingest(
    payload: IngestWebhookPayload,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Webhook-Secret header",
        )

    if payload.run_async:
        background_tasks.add_task(
            ingest_lade_to_minio_flow,
            source_file=payload.source_file,
            target_layer=payload.target_layer,
            limit_rows=payload.limit_rows,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "lade-ingest-to-minio",
            "source_file": payload.source_file,
            "target_layer": payload.target_layer,
            "limit_rows": payload.limit_rows,
        }

    result = ingest_lade_to_minio_flow(
        source_file=payload.source_file,
        target_layer=payload.target_layer,
        limit_rows=payload.limit_rows,
    )
    return {"accepted": True, "mode": "sync", "result": result}


@app.get("/objects")
def list_minio_objects(prefix: str = Query(default="")) -> dict[str, Any]:
    settings = get_settings()
    items = MinioStorageClient(settings).list_objects(prefix=prefix)
    return {"bucket": settings.minio_bucket, "count": len(items), "objects": items}


@app.get("/query/preview")
def query_preview(
    object_key: str = Query(..., description="Parquet object key in MinIO"),
    limit: int = Query(default=20, ge=1, le=500),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    settings = get_settings()
    storage = MinioStorageClient(settings)

    with tempfile.TemporaryDirectory(prefix="de-preview-") as tmp_dir:
        local_pq = storage.download_file(object_key, Path(tmp_dir) / "data.parquet")
        lf = pl.scan_parquet(local_pq)
        df = lf.head(limit).collect()
        total_rows = int(pl.scan_parquet(local_pq).select(pl.len()).collect().item())

    return {
        "object_key": object_key,
        "total_rows": total_rows,
        "columns": df.columns,
        "dtypes": {c: str(dt) for c, dt in zip(df.columns, df.dtypes, strict=True)},
        "rows": df.to_dicts(),
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


@app.post("/query/sql")
def query_sql(req: SqlQueryRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    cleaned_sql = req.sql.strip().rstrip(";")
    if not cleaned_sql.lower().startswith(("select", "with")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only read-only SELECT / WITH queries are allowed",
        )
    if _FORBIDDEN_SQL.search(cleaned_sql):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Forbidden SQL keyword detected",
        )

    settings = get_settings()
    storage = MinioStorageClient(settings)

    with tempfile.TemporaryDirectory(prefix="de-sql-") as tmp_dir:
        local_pq = storage.download_file(req.object_key, Path(tmp_dir) / "data.parquet")
        con = duckdb.connect(database=":memory:")
        try:
            con.execute(
                "CREATE VIEW data AS SELECT * FROM read_parquet(?)",
                [str(local_pq)],
            )
            cursor = con.execute(f"SELECT * FROM ({cleaned_sql}) AS _q LIMIT {req.max_rows}")
            col_names = [desc[0] for desc in cursor.description]
            raw_rows = cursor.fetchall()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"DuckDB query error: {exc}",
            ) from exc
        finally:
            con.close()

    rows = [dict(zip(col_names, r, strict=True)) for r in raw_rows]
    return {
        "object_key": req.object_key,
        "columns": col_names,
        "row_count": len(rows),
        "rows": rows,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


@app.get("/query/stats")
def query_numeric_stats(
    object_key: str = Query(...),
    column: str = Query(...),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    settings = get_settings()
    storage = MinioStorageClient(settings)

    with tempfile.TemporaryDirectory(prefix="de-stats-") as tmp_dir:
        local_pq = storage.download_file(object_key, Path(tmp_dir) / "data.parquet")
        s = pl.scan_parquet(local_pq).select(pl.col(column)).collect()[column]
        arr = s.cast(pl.Float64, strict=False).drop_nulls().to_numpy()

    if arr.size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Column '{column}' has no valid numeric values",
        )

    return {
        "object_key": object_key,
        "column": column,
        "count": int(arr.size),
        "min": round(float(np.min(arr)), 4),
        "p25": round(float(np.percentile(arr, 25)), 4),
        "median": round(float(np.median(arr)), 4),
        "mean": round(float(np.mean(arr)), 4),
        "std": round(float(np.std(arr)), 4),
        "p75": round(float(np.percentile(arr, 75)), 4),
        "p95": round(float(np.percentile(arr, 95)), 4),
        "max": round(float(np.max(arr)), 4),
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


@app.get("/warehouse/tables")
def list_warehouse_tables() -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    tables = wh.list_tables()
    return {
        "db_path": str(wh.db_path),
        "count": len(tables),
        "tables": tables,
    }


@app.post("/warehouse/sql")
def query_warehouse_sql(req: WarehouseSqlRequest) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    try:
        return wh.query_sql(req.sql, max_rows=req.max_rows)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Warehouse SQL error: {exc}",
        ) from exc


@app.post("/warehouse/sync/push")
def sync_warehouse_push(
    keep_snapshot: bool = Query(default=True),
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Webhook-Secret header",
        )
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    storage = MinioStorageClient(settings)
    return wh.push_to_minio(storage, keep_snapshot=keep_snapshot)


@app.post("/warehouse/sync/pull")
def sync_warehouse_pull(
    object_key: str = Query(default="warehouse/warehouse.duckdb"),
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Webhook-Secret header",
        )
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    storage = MinioStorageClient(settings)
    return wh.pull_from_minio(storage, object_key=object_key)


@app.post("/warehouse/sync/rebuild")
def sync_warehouse_rebuild(
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Webhook-Secret header",
        )
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    storage = MinioStorageClient(settings)
    return wh.rebuild_from_minio(storage)


def _require_webhook_secret(x_webhook_secret: str | None) -> None:
    settings = get_settings()
    if settings.webhook_secret and x_webhook_secret != settings.webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Webhook-Secret header",
        )


def _run_staged_upload_and_cleanup(
    staged_dir: str,
    staged_file: str,
    *,
    dataset_group: str,
    original_name: str,
    store_raw: bool,
    sync_duckdb: bool,
    upload_minio: bool,
    limit_rows: int | None,
    allow_large_pickle: bool,
) -> dict[str, Any]:
    try:
        return sync_file_to_lakehouse_flow(
            staged_file,
            dataset_group=dataset_group,
            original_name=original_name,
            store_raw=store_raw,
            sync_duckdb=sync_duckdb,
            upload_minio=upload_minio,
            limit_rows=limit_rows,
            allow_large_pickle=allow_large_pickle,
        )
    finally:
        shutil.rmtree(staged_dir, ignore_errors=True)


@app.post("/webhooks/sync/upload", status_code=status.HTTP_202_ACCEPTED)
async def webhook_sync_upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    dataset_group: str = Form(default="external"),
    store_raw: bool = Form(default=False),
    sync_duckdb: bool = Form(default=True),
    upload_minio: bool = Form(default=True),
    limit_rows: int | None = Form(default=None),
    allow_large_pickle: bool = Form(default=False),
    run_async: bool = Form(default=False),
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """External service uploads compressed (.zip, .gz, .xz, .tar.gz, .pkl.xz) or raw files."""
    _require_webhook_secret(x_webhook_secret)
    original_name = Path(file.filename or "upload.csv").name
    staged_dir = tempfile.mkdtemp(prefix="de-upload-")
    staged_file = str(Path(staged_dir) / original_name)

    try:
        with Path(staged_file).open("wb") as out_fh:
            while True:
                chunk = await file.read(4 * 1024 * 1024)
                if not chunk:
                    break
                out_fh.write(chunk)
    except Exception:
        shutil.rmtree(staged_dir, ignore_errors=True)
        raise

    if run_async:
        background_tasks.add_task(
            _run_staged_upload_and_cleanup,
            staged_dir,
            staged_file,
            dataset_group=dataset_group,
            original_name=original_name,
            store_raw=store_raw,
            sync_duckdb=sync_duckdb,
            upload_minio=upload_minio,
            limit_rows=limit_rows,
            allow_large_pickle=allow_large_pickle,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "sync-raw-file-to-lakehouse",
            "original_name": original_name,
            "dataset_group": dataset_group,
        }

    result = _run_staged_upload_and_cleanup(
        staged_dir,
        staged_file,
        dataset_group=dataset_group,
        original_name=original_name,
        store_raw=store_raw,
        sync_duckdb=sync_duckdb,
        upload_minio=upload_minio,
        limit_rows=limit_rows,
        allow_large_pickle=allow_large_pickle,
    )
    return {"accepted": True, "mode": "sync", "result": result}


@app.post("/webhooks/sync", status_code=status.HTTP_202_ACCEPTED)
async def webhook_sync_file(
    req: SyncFileWebhookRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Trigger lossless Bronze sync + schema extraction for a file in LaDe/."""
    _require_webhook_secret(x_webhook_secret)
    settings = get_settings()
    lade_root = settings.resolve_lade_dir()
    candidate = (lade_root / req.source_file).resolve()
    if not str(candidate).startswith(str(lade_root)) or not candidate.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File not found inside LaDe: {req.source_file}",
        )

    if req.run_async:
        background_tasks.add_task(
            sync_file_to_lakehouse_flow,
            str(candidate),
            dataset_group=req.dataset_group,
            original_name=candidate.name,
            store_raw=req.store_raw,
            sync_duckdb=req.sync_duckdb,
            upload_minio=req.upload_minio,
            limit_rows=req.limit_rows,
            allow_large_pickle=req.allow_large_pickle,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "sync-raw-file-to-lakehouse",
            "source_file": req.source_file,
            "dataset_group": req.dataset_group,
        }

    result = sync_file_to_lakehouse_flow(
        str(candidate),
        dataset_group=req.dataset_group,
        original_name=candidate.name,
        store_raw=req.store_raw,
        sync_duckdb=req.sync_duckdb,
        upload_minio=req.upload_minio,
        limit_rows=req.limit_rows,
        allow_large_pickle=req.allow_large_pickle,
    )
    return {"accepted": True, "mode": "sync", "result": result}


@app.post("/webhooks/sync/lade", status_code=status.HTTP_202_ACCEPTED)
async def webhook_sync_lade_batch(
    req: SyncLadeBatchRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Trigger batch Prefect sync for selected LaDe groups."""
    _require_webhook_secret(x_webhook_secret)
    invalid = [g for g in req.groups if g not in LADE_GROUP_FILES]
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown LaDe groups {invalid}. Allowed: {list(LADE_GROUP_FILES.keys())}",
        )

    if req.run_async:
        background_tasks.add_task(
            sync_lade_batch_flow,
            groups=req.groups,
            limit_rows=req.limit_rows,
            store_raw=req.store_raw,
            sync_duckdb=req.sync_duckdb,
            upload_minio=req.upload_minio,
            allow_large_pickle=req.allow_large_pickle,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "sync-lade-batch-to-lakehouse",
            "groups": req.groups,
        }

    result = sync_lade_batch_flow(
        groups=req.groups,
        limit_rows=req.limit_rows,
        store_raw=req.store_raw,
        sync_duckdb=req.sync_duckdb,
        upload_minio=req.upload_minio,
        allow_large_pickle=req.allow_large_pickle,
    )
    return {"accepted": True, "mode": "sync", "result": result}


@app.get("/schemas")
def list_extracted_schemas(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    items = wh.list_schemas(limit=limit)
    return {"count": len(items), "schemas": items}


@app.get("/schemas/{table_name}")
def get_extracted_schema(table_name: str) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    record = wh.get_schema(table_name)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Schema not found for table '{table_name}'",
        )
    return record


@app.post("/webhooks/build-medallion", status_code=status.HTTP_202_ACCEPTED)
async def webhook_build_medallion(
    req: BuildMedallionRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Trigger full Bronze -> Silver -> Gold Medallion pipeline for BE-13..BE-20."""
    _require_webhook_secret(x_webhook_secret)
    if req.run_async:
        background_tasks.add_task(
            build_logistics_medallion_flow,
            limit_rows=req.limit_rows,
            run_bronze_sync=req.run_bronze_sync,
            upload_minio=req.upload_minio,
            groups=req.groups,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "build-logistics-medallion",
            "limit_rows": req.limit_rows,
            "groups": req.groups,
        }

    result = build_logistics_medallion_flow(
        limit_rows=req.limit_rows,
        run_bronze_sync=req.run_bronze_sync,
        upload_minio=req.upload_minio,
        groups=req.groups,
    )
    return {"accepted": True, "mode": "sync", "result": result}


@app.post("/webhooks/crawl/openstreetmap", status_code=status.HTTP_202_ACCEPTED)
async def webhook_crawl_openstreetmap(
    req: CrawlOsmRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Pipeline 2: Trigger OpenStreetMap Overpass API crawl -> Raw Storage -> MinIO + DuckDB."""
    _require_webhook_secret(x_webhook_secret)
    if req.run_async:
        background_tasks.add_task(
            crawl_openstreetmap_flow,
            cities=req.cities,
            mode=req.mode,
            tile_deg=req.tile_deg,
            resume_batch_id=req.resume_batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "crawl-openstreetmap-to-lakehouse",
            "cities": req.cities,
            "crawl_mode": req.mode,
        }

    try:
        result = crawl_openstreetmap_flow(
            cities=req.cities,
            mode=req.mode,
            tile_deg=req.tile_deg,
            resume_batch_id=req.resume_batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return {"accepted": True, "mode": "sync", "result": result}


@app.post("/webhooks/crawl/open-meteo", status_code=status.HTTP_202_ACCEPTED)
async def webhook_crawl_open_meteo(
    req: CrawlOpenMeteoRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Pipeline 2: Trigger Open-Meteo Archive/Forecast API crawl -> Raw Storage -> MinIO + DuckDB."""
    _require_webhook_secret(x_webhook_secret)
    if req.run_async:
        background_tasks.add_task(
            crawl_open_meteo_flow,
            cities=req.cities,
            mode=req.mode,
            start_date=req.start_date,
            end_date=req.end_date,
            past_days=req.past_days,
            forecast_days=req.forecast_days,
            resume_batch_id=req.resume_batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "crawl-open-meteo-to-lakehouse",
            "cities": req.cities,
            "crawl_mode": req.mode,
        }

    try:
        result = crawl_open_meteo_flow(
            cities=req.cities,
            mode=req.mode,
            start_date=req.start_date,
            end_date=req.end_date,
            past_days=req.past_days,
            forecast_days=req.forecast_days,
            resume_batch_id=req.resume_batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return {"accepted": True, "mode": "sync", "result": result}


@app.post("/webhooks/crawl/replay", status_code=status.HTTP_202_ACCEPTED)
async def webhook_replay_external_batch(
    req: ReplayExternalBatchRequest,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Re-parse & reload an existing Pipeline 2 Raw Storage batch without calling external APIs."""
    _require_webhook_secret(x_webhook_secret)
    if req.run_async:
        background_tasks.add_task(
            replay_external_batch_flow,
            source_name=req.source_name,
            batch_id=req.batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
        return {
            "accepted": True,
            "mode": "async",
            "flow": "replay-external-raw-batch",
            "source_name": req.source_name,
            "batch_id": req.batch_id,
        }

    try:
        result = replay_external_batch_flow(
            source_name=req.source_name,
            batch_id=req.batch_id,
            upload_minio=req.upload_minio,
            sync_duckdb=req.sync_duckdb,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {"accepted": True, "mode": "sync", "result": result}


@app.get("/crawl/batches")
def list_external_crawl_batches(
    source_name: str | None = Query(default=None, description="Optional filter: openstreetmap or open_meteo"),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    """List Pipeline 2 raw batches with status, SHA-256 file manifests, and record counts."""
    settings = get_settings()
    batches = RawBatchWriter.list_batches(
        settings.resolve_raw_storage_dir(),
        source_name=source_name,
        limit=limit,
    )
    return {"count": len(batches), "batches": batches}
