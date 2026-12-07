"""End-to-End Multi-Source Orchestrator with Failure Isolation (AC-01..AC-14)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import RawBatchResult
from dataengineer.common.batch import generate_run_id
from dataengineer.common.config_loader import get_storage_path, load_contract, load_yaml
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_1_lade.extract import LaDeBatchExtractor
from dataengineer.pipeline_1_lade.inspect_files import inspect_and_manifest_lade
from dataengineer.pipeline_2_external.sources.openstreetmap import OpenStreetMapCollector
from dataengineer.pipeline_2_external.sources.weather import WeatherCollector
from dataengineer.processing.cleaning import clean_dataset
from dataengineer.processing.transformation import make_deterministic_id, transform_dataset
from dataengineer.processing.validation import validate_dataset
from dataengineer.quality.batch_status import BatchStatusTracker
from dataengineer.quality.quarantine import QuarantineManager
from dataengineer.quality.reports import QualityReporter
from dataengineer.selection.queries import DataSelector
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.loader import WarehouseLoader

DATASET_SPECS: dict[str, dict[str, Any]] = {
    "delivery": {
        "schema": "dataengineer/configs/schemas/lade_delivery.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
        "clean_req": ["order_id", "courier_id", "region_id", "aoi_id", "lng", "lat", "accept_time", "delivery_time", "ds"],
        "clean_num": ["courier_id", "region_id", "aoi_id", "aoi_type", "lng", "lat"],
        "clean_key": ["city", "order_id"],
        "order_by": "delivery_time",
    },
    "pickup": {
        "schema": "dataengineer/configs/schemas/lade_pickup.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
        "clean_req": ["order_id", "courier_id", "region_id", "aoi_id", "lng", "lat", "accept_time", "pickup_time", "ds"],
        "clean_num": ["courier_id", "region_id", "aoi_id", "aoi_type", "lng", "lat"],
        "clean_key": ["city", "order_id"],
        "order_by": "pickup_time",
    },
    "road_network": {
        "schema": "dataengineer/configs/schemas/lade_road_network.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
        "clean_req": ["osm_id", "fclass", "city", "geometry"],
        "clean_num": ["osm_id"],
        "clean_key": ["city", "osm_id"],
        "order_by": None,
    },
    "trajectory": {
        "schema": "dataengineer/configs/schemas/lade_trajectory.yaml",
        "rules": "dataengineer/configs/rules/lade_rules.yaml",
        "clean_req": ["ds", "postman_id", "gps_time", "lat", "lng"],
        "clean_num": ["lat", "lng"],
        "clean_key": ["postman_id", "ds", "gps_time"],
        "order_by": "gps_time",
    },
    "geographic_data": {
        "schema": "dataengineer/configs/schemas/openstreetmap.yaml",
        "rules": "dataengineer/configs/rules/openstreetmap_rules.yaml",
        "clean_req": ["osm_type", "osm_id", "city_std", "latitude", "longitude", "category"],
        "clean_num": ["osm_id", "latitude", "longitude"],
        "clean_key": ["osm_type", "osm_id"],
        "order_by": None,
    },
    "weather_data": {
        "schema": "dataengineer/configs/schemas/weather.yaml",
        "rules": "dataengineer/configs/rules/weather_rules.yaml",
        "clean_req": ["city_std", "obs_time", "temperature_c"],
        "clean_num": ["temperature_c", "precipitation_mm"],
        "clean_key": ["city_std", "obs_time"],
        "order_by": "obs_time",
    },
}


class MultiSourcePipelineRunner:
    """Runs Pipeline 1 and Pipeline 2 independently, processes batches, loads Warehouse, and exports Selection."""

    def __init__(
        self,
        contract_path: str | Path | None = None,
        *,
        duckdb_path_override: str | Path | None = None,
    ) -> None:
        self.contract = load_contract(contract_path)
        self.logger = get_logger("processing.runner")
        self.quarantine = QuarantineManager(self.contract)
        self.reporter = QualityReporter(self.contract)
        self.status_tracker = BatchStatusTracker(self.contract)
        self.cleaned_dir = get_storage_path(self.contract, "processed_cleaned_dir", create=True)
        self.transformed_dir = get_storage_path(self.contract, "processed_transformed_dir", create=True)
        self.valid_dir = get_storage_path(self.contract, "processed_valid_dir", create=True)
        self.conn = WarehouseConnection(self.contract, duckdb_path_override=duckdb_path_override)
        self.loader = WarehouseLoader(self.conn, self.contract)
        self.loader.initialize_schema()

    def process_raw_batch(self, raw_batch: RawBatchResult, *, run_id: str) -> dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()

        # Always register batch in metadata.ingestion_batches
        self.loader.record_metadata_rows(
            "ingestion_batches",
            [
                {
                    "batch_id": raw_batch.batch_id,
                    "pipeline_id": raw_batch.pipeline_id,
                    "source_name": raw_batch.source_name,
                    "dataset_group": raw_batch.dataset_group,
                    "raw_path": raw_batch.batch_dir.as_posix(),
                    "checksum_sha256": raw_batch.checksum_sha256,
                    "record_count": raw_batch.record_count,
                    "status": raw_batch.status,
                    "error_message": raw_batch.error_message,
                    "ingested_at": started_at,
                }
            ],
            ["batch_id"],
        )

        if raw_batch.status != "stored" or raw_batch.bronze_parquet is None:
            self.status_tracker.update(raw_batch.batch_id, status="failed")
            return {"batch_id": raw_batch.batch_id, "status": "failed", "reason": raw_batch.error_message}

        spec = DATASET_SPECS[raw_batch.dataset_group]
        schema_cfg = load_yaml(spec["schema"])
        rules_cfg = load_yaml(spec["rules"])
        target_schema = str(schema_cfg["target_schema"])
        target_table = str(schema_cfg["table_name"])
        pk_cols = list(schema_cfg["primary_key"])

        df_bronze = pd.read_parquet(raw_batch.bronze_parquet)
        source_filename = raw_batch.original_file.name if raw_batch.original_file else raw_batch.dataset_group

        # Task 4: Cleaning
        clean_out = clean_dataset(
            df_bronze,
            required_cols=spec["clean_req"],
            numeric_cols=spec["clean_num"],
            dedup_key_cols=spec["clean_key"],
            order_by_col=spec["order_by"],
        )
        clean_path = self.cleaned_dir / f"{raw_batch.batch_id}_cleaned.parquet"
        clean_out.cleaned_df.to_parquet(clean_path, index=False)
        _, q_clean_rows = self.quarantine.store_rejected(
            clean_out.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="CLEANING_REJECTION",
            reason="Failed required field or numeric type cleaning",
        )
        self.reporter.write_report(
            f"{raw_batch.batch_id}_cleaning_report.json",
            {
                "batch_id": raw_batch.batch_id,
                "rows_input": clean_out.rows_input,
                "rows_cleaned": clean_out.rows_cleaned,
                "rows_rejected": clean_out.rows_rejected,
                "rows_duplicates_removed": clean_out.rows_duplicates_removed,
                "reconciled": clean_out.reconciled,
                "breakdown": clean_out.breakdown,
            },
        )

        # Task 5: Transformation
        trf_out = transform_dataset(
            clean_out.cleaned_df,
            dataset_type=raw_batch.dataset_group,
            contract=self.contract,
            batch_id=raw_batch.batch_id,
            source_file=source_filename,
        )
        trf_path = self.transformed_dir / f"{raw_batch.batch_id}_transformed.parquet"
        trf_out.transformed_df.to_parquet(trf_path, index=False)
        _, q_trf_rows = self.quarantine.store_rejected(
            trf_out.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="TRANSFORMATION_REJECTION",
            reason="Failed timestamp, city_std, or WKT geometry transformation",
        )

        # Task 6: Validation
        val_out = validate_dataset(
            trf_out.transformed_df,
            dataset_type=raw_batch.dataset_group,
            schema_cfg=schema_cfg,
            rules_cfg=rules_cfg,
            contract=self.contract,
            run_id=run_id,
            batch_id=raw_batch.batch_id,
        )
        _, q_val_rows = self.quarantine.store_rejected(
            val_out.invalid_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="VALIDATION_BUSINESS_RULES",
            reason="Violated target plausibility bounds or primary key uniqueness",
            key_cols=pk_cols,
        )

        all_quarantine = q_clean_rows + q_trf_rows + q_val_rows
        self.loader.record_metadata_rows("dq_result", val_out.dq_rows, ["dq_id"])
        self.loader.record_metadata_rows("quarantine_records", all_quarantine, ["quarantine_id"])

        self.reporter.write_report(
            f"{raw_batch.batch_id}_validation_report.json",
            {
                "batch_id": raw_batch.batch_id,
                "batch_passed": val_out.batch_passed,
                "valid_rows": len(val_out.valid_df),
                "invalid_rows": len(val_out.invalid_df),
                "critical_fail_rate": val_out.critical_fail_rate,
                "error_summary": val_out.error_summary,
            },
        )

        if not val_out.batch_passed:
            self.status_tracker.update(raw_batch.batch_id, status="failed", details={"error": val_out.error_summary})
            return {
                "batch_id": raw_batch.batch_id,
                "status": "failed",
                "rows_in": clean_out.rows_input,
                "rows_valid": 0,
                "rows_quarantined": len(all_quarantine),
                "reason": val_out.error_summary,
            }

        valid_path = self.valid_dir / f"{raw_batch.batch_id}_valid.parquet"
        val_out.valid_df.to_parquet(valid_path, index=False)

        # Task 7: Load Warehouse
        load_rep = self.loader.load_validated_batch(
            val_out.valid_df,
            batch_id=raw_batch.batch_id,
            target_schema=target_schema,
            target_table=target_table,
            pk_cols=pk_cols,
        )
        finished_at = datetime.now(timezone.utc).isoformat()

        # Record pipeline_run & lineage_edge (UC6 & UC7)
        batch_run_id = f"{run_id}_{raw_batch.batch_id}"
        self.loader.record_metadata_rows(
            "pipeline_run",
            [
                {
                    "run_id": batch_run_id,
                    "pipeline_name": f"{raw_batch.pipeline_id}_{raw_batch.dataset_group}",
                    "batch_id": raw_batch.batch_id,
                    "params_json": json.dumps({"source": raw_batch.source_name, "table": target_table}),
                    "status": "loaded",
                    "rows_in": clean_out.rows_input,
                    "rows_out": len(val_out.valid_df),
                    "rows_quarantined": len(all_quarantine),
                    "started_at": started_at,
                    "finished_at": finished_at,
                }
            ],
            ["run_id"],
        )
        self.loader.record_metadata_rows(
            "lineage_edge",
            [
                {
                    "edge_id": make_deterministic_id("edge", batch_run_id, "bronze", "cleaned"),
                    "run_id": batch_run_id,
                    "batch_id": raw_batch.batch_id,
                    "source_table": f"raw_storage.{raw_batch.dataset_group}",
                    "target_table": f"cleaned.{target_table}",
                    "transformation": "TASK4_CLEANING",
                    "rows_in": clean_out.rows_input,
                    "rows_out": clean_out.rows_cleaned,
                },
                {
                    "edge_id": make_deterministic_id("edge", batch_run_id, "cleaned", "warehouse"),
                    "run_id": batch_run_id,
                    "batch_id": raw_batch.batch_id,
                    "source_table": f"cleaned.{target_table}",
                    "target_table": f"{target_schema}.{target_table}",
                    "transformation": "TASK5_6_7_TRANSFORM_VALIDATE_UPSERT",
                    "rows_in": clean_out.rows_cleaned,
                    "rows_out": len(val_out.valid_df),
                },
            ],
            ["edge_id"],
        )
        self.status_tracker.update(
            raw_batch.batch_id,
            status="loaded",
            pipeline_id=raw_batch.pipeline_id,
            source_name=raw_batch.source_name,
            details={"target": f"{target_schema}.{target_table}", "rows_loaded": len(val_out.valid_df)},
        )

        return {
            "batch_id": raw_batch.batch_id,
            "dataset_group": raw_batch.dataset_group,
            "status": "loaded",
            "rows_in": clean_out.rows_input,
            "rows_valid": len(val_out.valid_df),
            "rows_quarantined": len(all_quarantine),
            "load_report": load_rep,
        }

    def run_all(
        self,
        *,
        sample: bool = True,
        run_pipeline_1: bool = True,
        run_pipeline_2: bool = True,
        custom_collectors_p2: list[Any] | None = None,
    ) -> dict[str, Any]:
        run_id = generate_run_id("multisource")
        summary: dict[str, Any] = {
            "run_id": run_id,
            "warehouse_backend": self.conn.backend,
            "pipeline_1": {"status": "skipped", "batches": []},
            "pipeline_2": {"status": "skipped", "batches": []},
            "gold_analytics": {},
            "selection": {},
        }

        # Register data sources
        self.loader.record_metadata_rows(
            "data_sources",
            [
                {
                    "source_name": "lade",
                    "pipeline_id": "pipeline_1",
                    "source_type": "static_dataset",
                    "description": "Cainiao-AI/LaDe Last-Mile Delivery & Pickup Benchmark",
                },
                {
                    "source_name": "openstreetmap",
                    "pipeline_id": "pipeline_2",
                    "source_type": "public_api",
                    "description": "OpenStreetMap Overpass Urban Amenities & Shops",
                },
                {
                    "source_name": "weather",
                    "pipeline_id": "pipeline_2",
                    "source_type": "public_api",
                    "description": "Open-Meteo Historical Hourly Weather Archive",
                },
            ],
            ["source_name"],
        )

        # --- Isolated Execution Block 1: Pipeline 1 (LaDe) ---
        if run_pipeline_1:
            try:
                inspect_and_manifest_lade(sample=sample)
                lade_cfg = load_yaml("dataengineer/configs/sources/lade.yaml")
                p1_extractor = LaDeBatchExtractor(lade_cfg, self.contract)
                raw_batches_p1 = p1_extractor.collect(sample=sample)
                p1_outcomes = [self.process_raw_batch(b, run_id=run_id) for b in raw_batches_p1]
                summary["pipeline_1"] = {"status": "completed", "batches": p1_outcomes}
            except Exception as exc:
                self.logger.exception("Pipeline 1 encountered top-level failure (isolated from Pipeline 2)")
                summary["pipeline_1"] = {"status": "failed", "error": str(exc), "batches": []}

        # --- Isolated Execution Block 2: Pipeline 2 (External Sources) ---
        if run_pipeline_2:
            p2_outcomes: list[dict[str, Any]] = []
            p2_errors: list[str] = []
            collectors = custom_collectors_p2
            if collectors is None:
                osm_cfg = load_yaml("dataengineer/configs/sources/openstreetmap.yaml")
                w_cfg = load_yaml("dataengineer/configs/sources/weather_api.yaml")
                collectors = [
                    OpenStreetMapCollector(osm_cfg, self.contract),
                    WeatherCollector(w_cfg, self.contract),
                ]
            for col in collectors:
                try:
                    raw_batches = col.collect(sample=sample)
                    for rb in raw_batches:
                        p2_outcomes.append(self.process_raw_batch(rb, run_id=run_id))
                except Exception as exc:
                    self.logger.error("External collector %s failed (isolated): %s", col.source_name, exc)
                    p2_errors.append(f"{col.source_name}: {exc}")

            p2_status = "completed" if not p2_errors else ("partial_completed" if p2_outcomes else "failed")
            summary["pipeline_2"] = {"status": p2_status, "batches": p2_outcomes, "errors": p2_errors}

        # Refresh Gold Analytics & Export Multi-Mode Data Selection
        summary["gold_analytics"] = self.loader.refresh_dimensions_and_gold_marts(
            run_id=run_id, batch_id=run_id
        )
        selector = DataSelector(self.conn, self.contract)
        summary["selection"] = selector.export_all_modes()
        self.reporter.write_report(f"{run_id}_master_summary.json", summary)
        return summary

    def close(self) -> None:
        self.conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Multi-Source Data Engineering Pipeline.")
    parser.add_argument("--config", default=None, help="Path to contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True)
    mode.add_argument("--full", action="store_true", default=False)
    args = parser.parse_args()

    runner = MultiSourcePipelineRunner(args.config)
    try:
        res = runner.run_all(sample=not args.full)
        print(
            json.dumps(
                {
                    "run_id": res["run_id"],
                    "warehouse_backend": res["warehouse_backend"],
                    "p1_status": res["pipeline_1"]["status"],
                    "p1_batches": len(res["pipeline_1"]["batches"]),
                    "p2_status": res["pipeline_2"]["status"],
                    "p2_batches": len(res["pipeline_2"]["batches"]),
                    "gold_analytics": res["gold_analytics"],
                },
                indent=2,
            )
        )
    finally:
        runner.close()


if __name__ == "__main__":
    main()
