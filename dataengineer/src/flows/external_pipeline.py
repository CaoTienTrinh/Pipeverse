from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import polars as pl
from prefect import flow, get_run_logger, task

from src.config import get_settings
from src.crawlers import (
    CrawlMode,
    OpenMeteoCollector,
    OpenMeteoMode,
    OpenStreetMapCollector,
    RawBatchWriter,
    load_source_config,
)
from src.extractors import extract_schema_for_file
from src.storage import MinioStorageClient
from src.warehouse import DuckDBWarehouse

_OSM_POLARS_SCHEMA: dict[str, pl.DataType] = {
    "osm_type": pl.Utf8,
    "osm_id": pl.Int64,
    "city_code": pl.Utf8,
    "lat": pl.Float64,
    "lng": pl.Float64,
    "place_name": pl.Utf8,
    "tag_group": pl.Utf8,
    "category": pl.Utf8,
    "tags_json": pl.Utf8,
    "batch_id": pl.Utf8,
    "ingested_at": pl.Utf8,
}

_WEATHER_HOURLY_POLARS_SCHEMA: dict[str, pl.DataType] = {
    "city_code": pl.Utf8,
    "observed_at": pl.Utf8,
    "mmdd": pl.Utf8,
    "lat": pl.Float64,
    "lng": pl.Float64,
    "temperature_2m": pl.Float64,
    "relative_humidity_2m": pl.Float64,
    "precipitation": pl.Float64,
    "rain": pl.Float64,
    "snowfall": pl.Float64,
    "wind_speed_10m": pl.Float64,
    "cloud_cover": pl.Float64,
    "weather_code": pl.Int64,
    "api_mode": pl.Utf8,
    "batch_id": pl.Utf8,
    "ingested_at": pl.Utf8,
}

_WEATHER_DAILY_POLARS_SCHEMA: dict[str, pl.DataType] = {
    "city_code": pl.Utf8,
    "observed_date": pl.Utf8,
    "mmdd": pl.Utf8,
    "lat": pl.Float64,
    "lng": pl.Float64,
    "temperature_2m_max": pl.Float64,
    "temperature_2m_min": pl.Float64,
    "precipitation_sum": pl.Float64,
    "rain_sum": pl.Float64,
    "wind_speed_10m_max": pl.Float64,
    "weather_code": pl.Int64,
    "api_mode": pl.Utf8,
    "batch_id": pl.Utf8,
    "ingested_at": pl.Utf8,
}


def _write_records_to_parquet(
    records: list[dict[str, Any]],
    schema_map: dict[str, pl.DataType],
    target_path: Path,
) -> dict[str, Any]:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if records:
        df = pl.DataFrame(records, schema=schema_map)
    else:
        df = pl.DataFrame(schema=schema_map)
    df.write_parquet(target_path, compression="zstd")
    return {
        "rows": df.height,
        "cols": df.width,
        "parquet_size_bytes": target_path.stat().st_size,
    }


def _update_batch_metadata_status(
    batch_dir: Path,
    *,
    status: str,
    record_count: int | None = None,
    error_message: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    meta_path = batch_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["status"] = status
    if record_count is not None:
        meta["record_count"] = int(record_count)
    if error_message is not None:
        meta["error_message"] = error_message
    if extra:
        meta.update(extra)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


@task(name="collect-openstreetmap-raw")
def collect_openstreetmap_task(
    *,
    cities: list[str] | None = None,
    mode: CrawlMode = "sample",
    tile_deg: float | None = None,
    resume_batch_id: str | None = None,
    endpoints_override: list[str] | None = None,
) -> dict[str, Any]:
    logger = get_run_logger()
    settings = get_settings()
    collector = OpenStreetMapCollector(
        configs_dir=settings.resolve_configs_dir(),
        raw_storage_dir=settings.resolve_raw_storage_dir(),
    )
    out = collector.collect(
        cities=cities,
        mode=mode,
        tile_deg=tile_deg,
        resume_batch_id=resume_batch_id,
        endpoints_override=endpoints_override,
    )
    logger.info(
        "OSM raw batch stored: batch_id=%s raw_elements=%d",
        out["metadata"]["batch_id"],
        out["metadata"]["record_count"],
    )
    return out


@task(name="collect-open-meteo-raw")
def collect_open_meteo_task(
    *,
    cities: list[str] | None = None,
    mode: OpenMeteoMode = "archive",
    start_date: str | None = None,
    end_date: str | None = None,
    past_days: int | None = None,
    forecast_days: int | None = None,
    resume_batch_id: str | None = None,
    endpoint_override: str | None = None,
) -> dict[str, Any]:
    logger = get_run_logger()
    settings = get_settings()
    collector = OpenMeteoCollector(
        configs_dir=settings.resolve_configs_dir(),
        raw_storage_dir=settings.resolve_raw_storage_dir(),
    )
    out = collector.collect(
        cities=cities,
        mode=mode,
        start_date=start_date,
        end_date=end_date,
        past_days=past_days,
        forecast_days=forecast_days,
        resume_batch_id=resume_batch_id,
        endpoint_override=endpoint_override,
    )
    logger.info(
        "Open-Meteo raw batch stored: batch_id=%s raw_points=%d",
        out["metadata"]["batch_id"],
        out["metadata"]["record_count"],
    )
    return out


@task(name="upload-raw-batch-to-minio", retries=2, retry_delay_seconds=3)
def upload_raw_batch_to_minio_task(source_name: str, batch_id: str) -> list[dict[str, Any]]:
    settings = get_settings()
    writer = RawBatchWriter(
        raw_storage_dir=settings.resolve_raw_storage_dir(),
        source_name=source_name,
        batch_id=batch_id,
    )
    storage = MinioStorageClient(settings)
    return writer.upload_to_minio(storage)


@task(name="sync-external-parquet-to-lakehouse", retries=1)
def sync_external_parquet_to_lakehouse_task(
    *,
    local_parquet_path: str,
    dataset_group: str,
    table_name: str,
    key_columns: list[str],
    source_file: str,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    pq_path = Path(local_parquet_path)
    schema = extract_schema_for_file(pq_path, original_name=f"{table_name}.parquet")
    schema_dict = schema.model_dump()

    group_clean = dataset_group.strip("/")
    minio_pq_key = f"bronze/{group_clean}/{table_name}.parquet"
    minio_sc_key = f"schemas/{group_clean}/{table_name}.schema.json"

    minio_info: dict[str, Any] | None = None
    if upload_minio:
        storage = MinioStorageClient(settings)
        pq_up = storage.upload_file(pq_path, minio_pq_key, content_type="application/octet-stream")
        sc_bytes = json.dumps(schema_dict, ensure_ascii=False, indent=2).encode("utf-8")
        sc_up = storage.upload_bytes(sc_bytes, minio_sc_key, content_type="application/json")
        minio_info = {"bucket": storage.bucket, "parquet": pq_up, "schema": sc_up}

    duckdb_info: dict[str, Any] | None = None
    if sync_duckdb:
        wh = DuckDBWarehouse(settings.resolve_duckdb_path())
        upserted = wh.upsert_parquet(
            parquet_path=pq_path,
            layer="bronze",
            table_name=table_name,
            key_columns=key_columns,
            source_file=source_file,
            minio_object_key=minio_pq_key if upload_minio else None,
        )
        registered = wh.register_schema(
            dataset_group=dataset_group,
            table_name=table_name,
            canonical_file_type="parquet",
            compression="none",
            minio_parquet_key=minio_pq_key,
            minio_schema_key=minio_sc_key,
            row_count=upserted["row_count"],
            col_count=upserted["col_count"],
            schema_dict=schema_dict,
        )
        duckdb_info = {"table": upserted, "schema_registry": registered}

    return {
        "table_name": table_name,
        "minio": minio_info,
        "duckdb": duckdb_info,
    }


def _process_osm_raw_batch(
    batch_dir: Path,
    *,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    cfg = load_source_config("openstreetmap", settings.resolve_configs_dir())
    collector = OpenStreetMapCollector(
        configs_dir=settings.resolve_configs_dir(),
        raw_storage_dir=settings.resolve_raw_storage_dir(),
    )
    records = collector.parse_batch_from_raw(batch_dir)
    target_cfg = cfg["target"]
    batch_id = batch_dir.name

    raw_minio_uploads: list[dict[str, Any]] | None = None
    if upload_minio:
        raw_minio_uploads = upload_raw_batch_to_minio_task("openstreetmap", batch_id)

    with tempfile.TemporaryDirectory(prefix="de-osm-") as tmp_dir:
        pq_path = Path(tmp_dir) / f"{target_cfg['table_name']}.parquet"
        pq_stats = _write_records_to_parquet(records, _OSM_POLARS_SCHEMA, pq_path)
        lakehouse = sync_external_parquet_to_lakehouse_task(
            local_parquet_path=str(pq_path),
            dataset_group=target_cfg["dataset_group"],
            table_name=target_cfg["table_name"],
            key_columns=list(target_cfg["primary_key"]),
            source_file=f"pipeline_2/openstreetmap/{batch_id}",
            upload_minio=upload_minio,
            sync_duckdb=sync_duckdb,
        )

    final_status = "loaded" if sync_duckdb else "parsed"
    meta = _update_batch_metadata_status(
        batch_dir,
        status=final_status,
        record_count=len(records),
        extra={"extracted_tables": {target_cfg["table_name"]: pq_stats}},
    )
    return {
        "status": "completed",
        "source_name": "openstreetmap",
        "batch_id": batch_id,
        "batch_dir": str(batch_dir),
        "raw_minio_files": len(raw_minio_uploads) if raw_minio_uploads else 0,
        "parquet_stats": pq_stats,
        "lakehouse": lakehouse,
        "metadata": meta,
    }


def _process_open_meteo_raw_batch(
    batch_dir: Path,
    *,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    cfg = load_source_config("open_meteo", settings.resolve_configs_dir())
    collector = OpenMeteoCollector(
        configs_dir=settings.resolve_configs_dir(),
        raw_storage_dir=settings.resolve_raw_storage_dir(),
    )
    parsed = collector.parse_batch_from_raw(batch_dir)
    targets = cfg["targets"]
    dataset_group = str(targets["dataset_group"])
    batch_id = batch_dir.name

    raw_minio_uploads: list[dict[str, Any]] | None = None
    if upload_minio:
        raw_minio_uploads = upload_raw_batch_to_minio_task("open_meteo", batch_id)

    table_outputs: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="de-meteo-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        specs = [
            ("hourly", parsed["hourly"], _WEATHER_HOURLY_POLARS_SCHEMA, targets["hourly"]),
            ("daily", parsed["daily"], _WEATHER_DAILY_POLARS_SCHEMA, targets["daily"]),
        ]
        for key, records, pl_schema, t_cfg in specs:
            pq_path = tmp_root / f"{t_cfg['table_name']}.parquet"
            pq_stats = _write_records_to_parquet(records, pl_schema, pq_path)
            lh = sync_external_parquet_to_lakehouse_task(
                local_parquet_path=str(pq_path),
                dataset_group=dataset_group,
                table_name=t_cfg["table_name"],
                key_columns=list(t_cfg["primary_key"]),
                source_file=f"pipeline_2/open_meteo/{batch_id}",
                upload_minio=upload_minio,
                sync_duckdb=sync_duckdb,
            )
            table_outputs[key] = {"parquet_stats": pq_stats, "lakehouse": lh}

    final_status = "loaded" if sync_duckdb else "parsed"
    meta = _update_batch_metadata_status(
        batch_dir,
        status=final_status,
        record_count=len(parsed["hourly"]) + len(parsed["daily"]),
        extra={
            "extracted_tables": {
                k: v["parquet_stats"] for k, v in table_outputs.items()
            }
        },
    )
    return {
        "status": "completed",
        "source_name": "open_meteo",
        "batch_id": batch_id,
        "batch_dir": str(batch_dir),
        "raw_minio_files": len(raw_minio_uploads) if raw_minio_uploads else 0,
        "tables": table_outputs,
        "metadata": meta,
    }


@flow(name="crawl-openstreetmap-to-lakehouse")
def crawl_openstreetmap_flow(
    *,
    cities: list[str] | None = None,
    mode: CrawlMode = "sample",
    tile_deg: float | None = None,
    resume_batch_id: str | None = None,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
    endpoints_override: list[str] | None = None,
) -> dict[str, Any]:
    """Pipeline 2 Flow: Collect OpenStreetMap Overpass API -> Raw Storage -> Bronze Parquet + DuckDB."""
    collected = collect_openstreetmap_task(
        cities=cities,
        mode=mode,
        tile_deg=tile_deg,
        resume_batch_id=resume_batch_id,
        endpoints_override=endpoints_override,
    )
    return _process_osm_raw_batch(
        Path(collected["batch_dir"]),
        upload_minio=upload_minio,
        sync_duckdb=sync_duckdb,
    )


@flow(name="crawl-open-meteo-to-lakehouse")
def crawl_open_meteo_flow(
    *,
    cities: list[str] | None = None,
    mode: OpenMeteoMode = "archive",
    start_date: str | None = None,
    end_date: str | None = None,
    past_days: int | None = None,
    forecast_days: int | None = None,
    resume_batch_id: str | None = None,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
    endpoint_override: str | None = None,
) -> dict[str, Any]:
    """Pipeline 2 Flow: Collect Open-Meteo Archive/Forecast API -> Raw Storage -> Bronze Parquet + DuckDB."""
    collected = collect_open_meteo_task(
        cities=cities,
        mode=mode,
        start_date=start_date,
        end_date=end_date,
        past_days=past_days,
        forecast_days=forecast_days,
        resume_batch_id=resume_batch_id,
        endpoint_override=endpoint_override,
    )
    return _process_open_meteo_raw_batch(
        Path(collected["batch_dir"]),
        upload_minio=upload_minio,
        sync_duckdb=sync_duckdb,
    )


@flow(name="replay-external-raw-batch")
def replay_external_batch_flow(
    *,
    source_name: str,
    batch_id: str,
    upload_minio: bool = True,
    sync_duckdb: bool = True,
) -> dict[str, Any]:
    """Re-parse & reload an existing Raw Storage batch without calling external APIs again."""
    settings = get_settings()
    batch_dir = settings.resolve_raw_storage_dir() / "pipeline_2" / source_name / batch_id
    if not batch_dir.exists():
        raise FileNotFoundError(f"Raw batch not found: {batch_dir}")

    if source_name == "openstreetmap":
        return _process_osm_raw_batch(batch_dir, upload_minio=upload_minio, sync_duckdb=sync_duckdb)
    if source_name == "open_meteo":
        return _process_open_meteo_raw_batch(batch_dir, upload_minio=upload_minio, sync_duckdb=sync_duckdb)
    raise ValueError(f"Unsupported external source_name: {source_name!r}")


@flow(name="crawl-all-external-sources")
def crawl_all_external_flow(
    *,
    osm_cities: list[str] | None = None,
    osm_mode: CrawlMode = "sample",
    meteo_cities: list[str] | None = None,
    meteo_mode: OpenMeteoMode = "archive",
    upload_minio: bool = True,
    sync_duckdb: bool = True,
) -> dict[str, Any]:
    """
    Run both Pipeline 2 sources with strict failure isolation (AC-09):
    a failure in OpenStreetMap never blocks Open-Meteo and vice versa.
    """
    logger = get_run_logger()
    results: dict[str, Any] = {}

    try:
        results["openstreetmap"] = crawl_openstreetmap_flow(
            cities=osm_cities or ["yt"],
            mode=osm_mode,
            upload_minio=upload_minio,
            sync_duckdb=sync_duckdb,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("OpenStreetMap flow failed (isolated): %s", exc)
        results["openstreetmap"] = {"status": "failed", "error": str(exc)}

    try:
        results["open_meteo"] = crawl_open_meteo_flow(
            cities=meteo_cities,
            mode=meteo_mode,
            upload_minio=upload_minio,
            sync_duckdb=sync_duckdb,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error("Open-Meteo flow failed (isolated): %s", exc)
        results["open_meteo"] = {"status": "failed", "error": str(exc)}

    overall = (
        "completed"
        if all(v.get("status") == "completed" for v in results.values())
        else "partial_failure"
        if any(v.get("status") == "completed" for v in results.values())
        else "failed"
    )
    return {"status": overall, "sources": results}
