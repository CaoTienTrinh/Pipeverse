from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from prefect import flow, get_run_logger, task

from src.config import get_settings
from src.storage import MinioStorageClient
from src.warehouse import DuckDBWarehouse


def _detect_separator(file_path: Path) -> str:
    with file_path.open("r", encoding="utf-8", errors="replace") as fh:
        header = fh.readline()
    return "\t" if header.count("\t") > header.count(",") else ","


@task(name="convert-csv-to-parquet", retries=2, retry_delay_seconds=3)
def convert_csv_to_parquet_task(
    source_path: str,
    target_parquet_path: str,
    limit_rows: int | None = None,
) -> dict[str, Any]:
    logger = get_run_logger()
    src = Path(source_path)
    if not src.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    sep = _detect_separator(src)
    lf = pl.scan_csv(
        src,
        separator=sep,
        ignore_errors=True,
        infer_schema_length=2000,
    )
    if limit_rows is not None and limit_rows > 0:
        lf = lf.head(limit_rows)

    df = lf.collect()
    out_path = Path(target_parquet_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out_path, compression="zstd")

    # Quick NumPy numeric summary for observability
    numeric_summary: dict[str, dict[str, float]] = {}
    for col in df.columns:
        if df[col].dtype.is_numeric():
            arr = df[col].drop_nulls().to_numpy()
            if arr.size > 0:
                numeric_summary[col] = {
                    "mean": round(float(np.mean(arr)), 4),
                    "std": round(float(np.std(arr)), 4),
                    "p50": round(float(np.percentile(arr, 50)), 4),
                    "p95": round(float(np.percentile(arr, 95)), 4),
                }
        if len(numeric_summary) >= 5:
            break

    logger.info(
        "Converted %s -> %s (%d rows x %d cols, sep=%r)",
        src.name,
        out_path.name,
        df.height,
        df.width,
        sep,
    )
    return {
        "rows": df.height,
        "cols": df.width,
        "columns": df.columns,
        "delimiter": "\\t" if sep == "\t" else sep,
        "parquet_size_bytes": out_path.stat().st_size,
        "numeric_summary": numeric_summary,
    }


@task(name="upload-parquet-to-minio", retries=2, retry_delay_seconds=3)
def upload_parquet_to_minio_task(
    local_parquet_path: str,
    object_key: str,
) -> dict[str, Any]:
    settings = get_settings()
    storage = MinioStorageClient(settings)
    return storage.upload_file(
        local_parquet_path,
        object_key,
        content_type="application/octet-stream",
    )


@task(name="load-parquet-to-duckdb", retries=1)
def load_parquet_to_duckdb_task(
    local_parquet_path: str,
    target_layer: str,
    table_name: str,
    source_file: str,
    minio_object_key: str,
) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    return wh.load_parquet(
        parquet_path=local_parquet_path,
        layer=target_layer,
        table_name=table_name,
        source_file=source_file,
        minio_object_key=minio_object_key,
    )


@flow(name="lade-ingest-to-minio")
def ingest_lade_to_minio_flow(
    source_file: str,
    target_layer: str = "bronze",
    limit_rows: int | None = 50_000,
) -> dict[str, Any]:
    """
    Prefect 3 Flow:
    1. Stream-read LaDe CSV/TSV with Polars + NumPy metrics
    2. Write zstd-compressed Parquet
    3. Upload to MinIO lakehouse bucket
    4. Materialize real table in persistent DuckDB Warehouse
    """
    settings = get_settings()
    lade_root = settings.resolve_lade_dir()
    candidate = (lade_root / source_file).resolve()
    if not str(candidate).startswith(str(lade_root)):
        raise ValueError("source_file must stay inside LaDe directory")
    if not candidate.exists():
        raise FileNotFoundError(f"File not found inside LaDe: {source_file}")

    safe_stem = candidate.stem.replace(" ", "_")
    object_key = f"{target_layer.strip('/')}/{safe_stem}.parquet"

    with tempfile.TemporaryDirectory(prefix="lade-flow-") as tmp_dir:
        local_parquet = Path(tmp_dir) / f"{safe_stem}.parquet"
        stats = convert_csv_to_parquet_task(
            str(candidate),
            str(local_parquet),
            limit_rows=limit_rows,
        )
        uploaded = upload_parquet_to_minio_task(str(local_parquet), object_key)
        warehouse_info = load_parquet_to_duckdb_task(
            local_parquet_path=str(local_parquet),
            target_layer=target_layer.split("/")[0],
            table_name=safe_stem,
            source_file=source_file,
            minio_object_key=object_key,
        )

    return {
        "status": "completed",
        "source_file": source_file,
        "storage": uploaded,
        "warehouse": warehouse_info,
        "stats": stats,
    }
