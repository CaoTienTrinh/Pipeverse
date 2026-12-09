from __future__ import annotations

from typing import Any

from prefect import flow, get_run_logger, task

from src.config import get_settings
from src.flows.sync_pipeline import sync_lade_batch_flow
from src.transforms import build_gold_logistics_marts, build_silver_logistics_tables


@task(name="build-silver-logistics")
def build_silver_logistics_task(db_path: str) -> dict[str, Any]:
    logger = get_run_logger()
    report = build_silver_logistics_tables(db_path)
    logger.info(
        "Silver built: delivery=%d, pickup=%d, invalid_coords=%d, invalid_dur=%d",
        report["silver_delivery_rows"],
        report["silver_pickup_rows"],
        report["invalid_coord_flagged"],
        report["invalid_duration_flagged"],
    )
    return report


@task(name="build-gold-logistics")
def build_gold_logistics_task(db_path: str) -> dict[str, Any]:
    logger = get_run_logger()
    report = build_gold_logistics_marts(db_path)
    logger.info("Gold marts built: %s", report["mart_row_counts"])
    return report


@flow(name="build-logistics-medallion")
def build_logistics_medallion_flow(
    *,
    limit_rows: int | None = 100_000,
    run_bronze_sync: bool = True,
    upload_minio: bool = True,
    groups: list[str] | None = None,
) -> dict[str, Any]:
    """
    Full Medallion Pipeline for Group C Logistics Analytics (BE-13..BE-20):
      Phase 1: Bronze Real Sync (10 city files: delivery + pickup)
      Phase 2: Silver Normalization (timestamps, composite keys, SLA, city BBox, spatial grids)
      Phase 3: Gold Analytical Marts (7 pre-aggregated tables in DuckDB)
    """
    settings = get_settings()
    db_path = str(settings.resolve_duckdb_path())

    bronze_report: dict[str, Any] | None = None
    if run_bronze_sync:
        selected_groups = groups or ["delivery", "pickup"]
        bronze_report = sync_lade_batch_flow(
            groups=selected_groups,
            limit_rows=limit_rows,
            store_raw=False,
            sync_duckdb=True,
            upload_minio=upload_minio,
        )

    silver_report = build_silver_logistics_task(db_path)
    gold_report = build_gold_logistics_task(db_path)

    return {
        "status": "completed",
        "db_path": db_path,
        "limit_rows": limit_rows,
        "bronze": (
            {"runs": bronze_report["runs"], "groups": bronze_report["groups"]}
            if bronze_report
            else None
        ),
        "silver": silver_report,
        "gold": gold_report,
    }
