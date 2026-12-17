from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from prefect import flow, get_run_logger, task

from src.config import get_settings
from src.extractors import (
    ExtractedSchema,
    decompress_to_directory,
    extract_schema_for_file,
    normalize_and_write_parquet,
)
from src.quality import detect_schema_drift, evaluate_table_contract
from src.storage import MinioStorageClient
from src.warehouse import DuckDBWarehouse

LADE_GROUP_FILES: dict[str, list[str]] = {
    "delivery": [
        "delivery/delivery_jl.csv",
        "delivery/delivery_yt.csv",
        "delivery/delivery_cq.csv",
        "delivery/delivery_sh.csv",
        "delivery/delivery_hz.csv",
    ],
    "pickup": [
        "pickup/pickup_jl.csv",
        "pickup/pickup_yt.csv",
        "pickup/pickup_cq.csv",
        "pickup/pickup_sh.csv",
        "pickup/pickup_hz.csv",
    ],
    "five_cities": [
        "delivery_five_cities.csv",
        "pickup_five_cities.csv",
    ],
    "road_network": [
        "road-network/roads.csv",
    ],
    "trajectory_pkl": [
        "data_with_trajectory_20s/delivery_five_cities.pkl.xz",
        "data_with_trajectory_20s/pickup_five_cities.pkl.xz",
    ],
}


@task(name="detect-and-decompress", retries=1)
def detect_and_decompress_task(
    source_path: str,
    dest_dir: str,
    *,
    allow_large_pickle: bool = False,
) -> list[dict[str, Any]]:
    logger = get_run_logger()
    items = decompress_to_directory(
        source_path,
        dest_dir,
        allow_large_pickle=allow_large_pickle,
    )
    logger.info(
        "Detected & decompressed %s -> %d file(s)",
        Path(source_path).name,
        len(items),
    )
    return [
        {
            "path": str(item.path),
            "original_name": item.original_name,
            "compression": item.compression,
            "original_size_bytes": item.original_size_bytes,
            "decompressed_size_bytes": item.decompressed_size_bytes,
        }
        for item in items
    ]


@task(name="extract-schema-by-type")
def extract_schema_by_type_task(item: dict[str, Any]) -> dict[str, Any]:
    logger = get_run_logger()
    schema = extract_schema_for_file(
        item["path"],
        original_name=item["original_name"],
        compression=item["compression"],
        original_size_bytes=item["original_size_bytes"],
    )
    logger.info(
        "Extracted schema for %s: canonical_type=%s, cols=%d",
        schema.file_metadata.original_name,
        schema.file_metadata.canonical_file_type,
        schema.file_metadata.col_count,
    )
    return schema.model_dump()


@task(name="normalize-and-write-parquet")
def normalize_and_write_parquet_task(
    decompressed_path: str,
    schema_dict: dict[str, Any],
    target_parquet_path: str,
    *,
    limit_rows: int | None = None,
) -> dict[str, Any]:
    schema = ExtractedSchema.model_validate(schema_dict)
    return normalize_and_write_parquet(
        decompressed_path,
        canonical_file_type=schema.file_metadata.canonical_file_type,
        schema=schema,
        target_parquet_path=target_parquet_path,
        limit_rows=limit_rows,
    )


@task(name="upload-artifacts-to-minio", retries=2, retry_delay_seconds=3)
def upload_artifacts_to_minio_task(
    *,
    decompressed_path: str,
    local_parquet_path: str,
    schema_dict: dict[str, Any],
    dataset_group: str,
    store_raw: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    storage = MinioStorageClient(settings)
    meta = schema_dict["file_metadata"]
    group_clean = dataset_group.strip("/") or "lade"
    norm_name = meta["normalized_name"]
    norm_filename = meta["normalized_filename"]

    parquet_key = f"bronze/{group_clean}/{norm_name}.parquet"
    schema_key = f"schemas/{group_clean}/{norm_name}.schema.json"

    parquet_up = storage.upload_file(
        local_parquet_path,
        parquet_key,
        content_type="application/octet-stream",
    )
    schema_bytes = json.dumps(schema_dict, ensure_ascii=False, indent=2).encode("utf-8")
    schema_up = storage.upload_bytes(
        schema_bytes,
        schema_key,
        content_type="application/json",
    )

    raw_up: dict[str, Any] | None = None
    if store_raw:
        raw_key = f"raw/{group_clean}/{norm_filename}"
        raw_up = storage.upload_file(
            decompressed_path,
            raw_key,
            content_type="application/octet-stream",
        )

    return {
        "bucket": storage.bucket,
        "parquet": parquet_up,
        "schema": schema_up,
        "raw": raw_up,
    }


@task(name="load-and-register-duckdb", retries=1)
def load_and_register_duckdb_task(
    *,
    local_parquet_path: str,
    dataset_group: str,
    schema_dict: dict[str, Any],
    minio_parquet_key: str,
    minio_schema_key: str,
    source_file: str,
    run_quality_gate: bool = True,
    strict_gate: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    meta = schema_dict["file_metadata"]
    table_name = meta["normalized_name"]

    # Fetch previous baseline schema BEFORE registering new schema
    previous_record = wh.get_schema(table_name)

    loaded = wh.load_parquet(
        parquet_path=local_parquet_path,
        layer="bronze",
        table_name=table_name,
        source_file=source_file,
        minio_object_key=minio_parquet_key,
    )
    registered = wh.register_schema(
        dataset_group=dataset_group,
        table_name=table_name,
        canonical_file_type=meta["canonical_file_type"],
        compression=meta["compression"],
        minio_parquet_key=minio_parquet_key,
        minio_schema_key=minio_schema_key,
        row_count=loaded["row_count"],
        col_count=loaded["col_count"],
        schema_dict=schema_dict,
    )

    drift_report = detect_schema_drift(
        table_name=table_name,
        previous_schema=previous_record["schema"] if previous_record else None,
        current_schema=schema_dict,
        previous_schema_id=previous_record["schema_id"] if previous_record else None,
        current_schema_id=registered["schema_id"],
    )
    drift_recorded = wh.record_drift_event(drift_report.model_dump())

    quality_report_dict: dict[str, Any] | None = None
    if run_quality_gate:
        q_report = evaluate_table_contract(
            wh.db_path,
            table_name=table_name,
            schema_name="bronze",
        )
        quality_report_dict = q_report.model_dump()

    if strict_gate:
        if drift_report.has_breaking_drift:
            raise ValueError(f"Strict gate blocked due to breaking schema drift: {drift_report.summary}")
        if quality_report_dict and quality_report_dict["status"] == "FAIL":
            raise ValueError(
                f"Strict gate blocked due to Quality Contract FAIL on '{table_name}' "
                f"({quality_report_dict['failed_rules']} failed rules)"
            )

    return {
        "table": loaded,
        "schema_registry": registered,
        "schema_drift": drift_recorded,
        "quality_gate": quality_report_dict,
    }


@flow(name="sync-raw-file-to-lakehouse")
def sync_file_to_lakehouse_flow(
    source_path: str,
    *,
    dataset_group: str = "lade",
    original_name: str | None = None,
    store_raw: bool = False,
    sync_duckdb: bool = True,
    upload_minio: bool = True,
    limit_rows: int | None = None,
    allow_large_pickle: bool = False,
    run_quality_gate: bool = True,
    strict_gate: bool = False,
) -> dict[str, Any]:
    """
    Lossless Bronze-layer Prefect 3 Flow:
    1. Detect compression by magic bytes & safely decompress (.zip, .gz, .xz, .tar.gz, .pkl.xz)
    2. Normalize canonical file type name (e.g., roads.csv -> tsv)
    3. Extract standardized schema via type-specific Schema Extractor Registry
    4. Normalize physical data types ONLY (zero row loss) -> zstd Parquet
    5. Store Parquet + Schema JSON (+ optional raw) in MinIO & register in DuckDB Warehouse
    """
    src = Path(source_path).resolve()
    results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="de-sync-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        decompressed_items = detect_and_decompress_task(
            str(src),
            str(tmp_root / "unpacked"),
            allow_large_pickle=allow_large_pickle,
        )

        for idx, item in enumerate(decompressed_items):
            if (
                original_name
                and len(decompressed_items) == 1
                and item["compression"] not in ("zip", "tar_gz")
            ):
                item["original_name"] = original_name

            schema_dict = extract_schema_by_type_task(item)
            norm_name = schema_dict["file_metadata"]["normalized_name"]
            local_pq = tmp_root / "parquet" / f"{idx}_{norm_name}.parquet"

            pq_stats = normalize_and_write_parquet_task(
                item["path"],
                schema_dict,
                str(local_pq),
                limit_rows=limit_rows,
            )

            minio_info: dict[str, Any] | None = None
            minio_pq_key = f"bronze/{dataset_group.strip('/') or 'lade'}/{norm_name}.parquet"
            minio_sc_key = f"schemas/{dataset_group.strip('/') or 'lade'}/{norm_name}.schema.json"

            if upload_minio:
                minio_info = upload_artifacts_to_minio_task(
                    decompressed_path=item["path"],
                    local_parquet_path=str(local_pq),
                    schema_dict=schema_dict,
                    dataset_group=dataset_group,
                    store_raw=store_raw,
                )

            duckdb_info: dict[str, Any] | None = None
            if sync_duckdb:
                duckdb_info = load_and_register_duckdb_task(
                    local_parquet_path=str(local_pq),
                    dataset_group=dataset_group,
                    schema_dict=schema_dict,
                    minio_parquet_key=minio_pq_key,
                    minio_schema_key=minio_sc_key,
                    source_file=item["original_name"],
                    run_quality_gate=run_quality_gate,
                    strict_gate=strict_gate,
                )

            results.append(
                {
                    "original_name": item["original_name"],
                    "normalized_name": norm_name,
                    "compression": item["compression"],
                    "canonical_file_type": schema_dict["file_metadata"]["canonical_file_type"],
                    "parquet_stats": pq_stats,
                    "minio": minio_info,
                    "duckdb": duckdb_info,
                    "schema": schema_dict,
                }
            )

    return {
        "status": "completed",
        "dataset_group": dataset_group,
        "files_processed": len(results),
        "items": results,
    }


@flow(name="sync-lade-batch-to-lakehouse")
def sync_lade_batch_flow(
    groups: list[str] | None = None,
    *,
    limit_rows: int | None = 50_000,
    store_raw: bool = False,
    sync_duckdb: bool = True,
    upload_minio: bool = True,
    allow_large_pickle: bool = False,
) -> dict[str, Any]:
    """Batch sync selected groups of dataengineer/LaDe into MinIO + DuckDB Warehouse."""
    settings = get_settings()
    lade_root = settings.resolve_lade_dir()
    selected = groups or ["delivery", "road_network"]
    batch_results: list[dict[str, Any]] = []

    for group in selected:
        rel_files = LADE_GROUP_FILES.get(group, [])
        for rel in rel_files:
            candidate = (lade_root / rel).resolve()
            if not candidate.exists():
                continue
            out = sync_file_to_lakehouse_flow(
                str(candidate),
                dataset_group=f"lade/{group}",
                original_name=candidate.name,
                store_raw=store_raw,
                sync_duckdb=sync_duckdb,
                upload_minio=upload_minio,
                limit_rows=limit_rows,
                allow_large_pickle=allow_large_pickle,
            )
            batch_results.append(out)

    return {
        "status": "completed",
        "groups": selected,
        "runs": len(batch_results),
        "results": batch_results,
    }
