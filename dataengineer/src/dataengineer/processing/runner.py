# Mục đích: Bộ điều phối chạy độc lập Pipeline 1 (LaDe) & Pipeline 2 (OSM, Open-Meteo), cô lập lỗi và nạp Data Warehouse (AC-01..AC-14).

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import get_storage_path, load_contract, load_yaml
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_1_lade.extract import LaDeBatchExtractor
from dataengineer.pipeline_1_lade.inspect_files import inspect_and_manifest_lade
from dataengineer.pipeline_2_external.sources.openstreetmap import OpenStreetMapCollector
from dataengineer.pipeline_2_external.sources.weather import WeatherCollector
from dataengineer.processing.cleaning import clean_dataset
from dataengineer.processing.transformation import transform_dataset
from dataengineer.processing.validation import validate_dataset
from dataengineer.quality.batch_status import BatchStatusTracker
from dataengineer.quality.quarantine import QuarantineManager
from dataengineer.quality.reports import QualityReporter
from dataengineer.selection.queries import DataSelector
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.loader import WarehouseLoader

# Cấu hình ánh xạ từng nhóm dữ liệu với file schema, tập luật kiểm định và khóa làm sạch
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
    # Điều phối luồng xử lý từ Raw Storage -> Cleaned -> Transformed -> Valid -> 4-Schema Warehouse -> Selected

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

        # Khởi tạo các thư mục lưu trữ trung gian giữa các tầng xử lý
        self.cleaned_dir = get_storage_path(self.contract, "processed_cleaned_dir", create=True)
        self.transformed_dir = get_storage_path(self.contract, "processed_transformed_dir", create=True)
        self.valid_dir = get_storage_path(self.contract, "processed_valid_dir", create=True)

        # Khởi tạo kết nối Data Warehouse và chạy DDL tạo đủ 4 schema nếu chưa tồn tại
        self.conn = WarehouseConnection(self.contract, duckdb_path_override=duckdb_path_override)
        self.loader = WarehouseLoader(self.conn, self.contract)
        self.loader.initialize_schema()

    def _upsert_batch_metadata(self, raw_batch: RawBatchResult, *, status: str, started_at: str, error: str | None = None) -> None:
        # Đồng bộ trạng thái batch vào bảng `metadata.ingestion_batches` trong Data Warehouse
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
                    "status": status,
                    "error_message": error,
                    "ingested_at": started_at,
                }
            ],
            ["batch_id"],
        )

    def process_raw_batch(self, raw_batch: RawBatchResult, *, refresh_summary: bool = True) -> dict[str, Any]:
        # Xử lý trọn vẹn 1 batch theo đúng 6 trạng thái: `stored -> cleaned -> transformed -> validated -> loaded` (hoặc `failed`)
        started_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._upsert_batch_metadata(raw_batch, status=raw_batch.status, started_at=started_at, error=raw_batch.error_message)

        if raw_batch.status != "stored" or raw_batch.extracted_parquet is None:
            err_msg = raw_batch.error_message or "Batch lỗi ngay từ bước lưu trữ Raw Storage"
            self.loader.log_ingestion_event(batch_id=raw_batch.batch_id, stage="raw_storage", level="ERROR", message=err_msg)
            self.status_tracker.update(
                raw_batch.batch_id,
                status="failed",
                pipeline_id=raw_batch.pipeline_id,
                source_name=raw_batch.source_name,
                details={"error": err_msg},
            )
            return {"batch_id": raw_batch.batch_id, "status": "failed", "reason": err_msg}

        # Ghi nhận trạng thái khởi đầu `stored`
        self.status_tracker.update(
            raw_batch.batch_id,
            status="stored",
            pipeline_id=raw_batch.pipeline_id,
            source_name=raw_batch.source_name,
        )

        spec = DATASET_SPECS[raw_batch.dataset_group]
        schema_cfg = load_yaml(spec["schema"])
        rules_cfg = load_yaml(spec["rules"])
        target_schema = str(schema_cfg["target_schema"])
        target_table = str(schema_cfg["table_name"])
        pk_cols = list(schema_cfg["primary_key"])

        df_raw = pd.read_parquet(raw_batch.extracted_parquet)
        source_filename = raw_batch.original_file.name if raw_batch.original_file else raw_batch.dataset_group

        # Task 4: Làm sạch dữ liệu (Cleaning) + đối soát tổng số dòng không thất thoát
        clean_out = clean_dataset(
            df_raw,
            required_cols=spec["clean_req"],
            numeric_cols=spec["clean_num"],
            dedup_key_cols=spec["clean_key"],
            order_by_col=spec["order_by"],
        )
        clean_path = self.cleaned_dir / f"{raw_batch.batch_id}_cleaned.parquet"
        clean_out.cleaned_df.to_parquet(clean_path, index=False, compression="snappy")
        _, q_clean_rows = self.quarantine.store_rejected(
            clean_out.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="CLEANING_REJECTION",
            reason="Thiếu trường bắt buộc hoặc sai kiểu số ở bước Cleaning",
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
        self.status_tracker.update(raw_batch.batch_id, status="cleaned", details={"rows_cleaned": clean_out.rows_cleaned})

        # Task 5: Biến đổi dữ liệu (Transformation) về đúng schema mục tiêu
        trf_out = transform_dataset(
            clean_out.cleaned_df,
            dataset_type=raw_batch.dataset_group,
            contract=self.contract,
            batch_id=raw_batch.batch_id,
            source_file=source_filename,
        )
        trf_path = self.transformed_dir / f"{raw_batch.batch_id}_transformed.parquet"
        trf_out.transformed_df.to_parquet(trf_path, index=False, compression="snappy")
        _, q_trf_rows = self.quarantine.store_rejected(
            trf_out.rejected_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="TRANSFORMATION_REJECTION",
            reason="Lỗi chuẩn hóa thời gian, tên thành phố hoặc hình học WKT",
        )
        self.status_tracker.update(
            raw_batch.batch_id,
            status="transformed",
            details={"rows_transformed": len(trf_out.transformed_df)},
        )

        # Task 6: Kiểm định chất lượng (Validation) — tách dòng lỗi sang Quarantine và kiểm tra ngưỡng hủy Batch
        val_out = validate_dataset(
            trf_out.transformed_df,
            dataset_type=raw_batch.dataset_group,
            schema_cfg=schema_cfg,
            rules_cfg=rules_cfg,
            contract=self.contract,
            batch_id=raw_batch.batch_id,
        )
        _, q_val_rows = self.quarantine.store_rejected(
            val_out.invalid_df,
            batch_id=raw_batch.batch_id,
            table_name=target_table,
            rule_violated="VALIDATION_BUSINESS_RULES",
            reason="Vi phạm quy tắc nghiệp vụ hoặc trùng khóa chính",
            key_cols=pk_cols,
        )

        # Lưu toàn bộ danh sách dòng bị cách ly vào bảng `metadata.quarantine_records`
        all_quarantine = q_clean_rows + q_trf_rows + q_val_rows
        self.loader.record_metadata_rows("quarantine_records", all_quarantine, ["quarantine_id"])

        self.reporter.write_report(
            f"{raw_batch.batch_id}_validation_report.json",
            {
                "batch_id": raw_batch.batch_id,
                "batch_passed": val_out.batch_passed,
                "valid_rows": len(val_out.valid_df),
                "invalid_rows": len(val_out.invalid_df),
                "critical_fail_rate": val_out.critical_fail_rate,
                "rule_summaries": val_out.rule_summaries,
                "error_summary": val_out.error_summary,
            },
        )

        if not val_out.batch_passed:
            err_msg = val_out.error_summary or "Batch vượt ngưỡng tỷ lệ lỗi cho phép"
            self.loader.log_ingestion_event(batch_id=raw_batch.batch_id, stage="validation", level="ERROR", message=err_msg)
            self._upsert_batch_metadata(raw_batch, status="failed", started_at=started_at, error=err_msg)
            self.status_tracker.update(raw_batch.batch_id, status="failed", details={"error": err_msg})
            return {
                "batch_id": raw_batch.batch_id,
                "status": "failed",
                "rows_in": clean_out.rows_input,
                "rows_valid": 0,
                "rows_quarantined": len(all_quarantine),
                "reason": err_msg,
            }

        valid_path = self.valid_dir / f"{raw_batch.batch_id}_valid.parquet"
        val_out.valid_df.to_parquet(valid_path, index=False, compression="snappy")
        self.status_tracker.update(raw_batch.batch_id, status="validated", details={"rows_valid": len(val_out.valid_df)})

        # Task 7: Nạp dữ liệu chống trùng lặp (Idempotent Upsert) vào Data Warehouse
        load_rep = self.loader.load_validated_batch(
            val_out.valid_df,
            batch_id=raw_batch.batch_id,
            target_schema=target_schema,
            target_table=target_table,
            pk_cols=pk_cols,
            refresh_summary=refresh_summary,
        )
        self.loader.log_ingestion_event(
            batch_id=raw_batch.batch_id,
            stage="warehouse_load",
            level="INFO",
            message=(
                f"Đã nạp {len(val_out.valid_df)} dòng vào {target_schema}.{target_table} "
                f"(thêm mới={load_rep['rows_inserted']}, cập nhật={load_rep['rows_updated']}, cách ly={len(all_quarantine)})"
            ),
        )
        self._upsert_batch_metadata(raw_batch, status="loaded", started_at=started_at)
        self.status_tracker.update(
            raw_batch.batch_id,
            status="loaded",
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
        # Chạy độc lập Pipeline 1 và Pipeline 2 (cô lập lỗi AC-09), sau đó trích xuất các gói dữ liệu đầu ra (Task 8)
        execution_id = generate_batch_id("pipeline", "exec")
        summary: dict[str, Any] = {
            "execution_id": execution_id,
            "warehouse_backend": self.conn.backend,
            "pipeline_1": {"status": "skipped", "batches": []},
            "pipeline_2": {"status": "skipped", "batches": []},
            "selection": {},
        }

        # Khai báo danh mục 3 nguồn dữ liệu chuẩn vào `metadata.data_sources`
        self.loader.record_metadata_rows(
            "data_sources",
            [
                {
                    "source_name": "lade",
                    "pipeline_id": "pipeline_1",
                    "source_type": "static_dataset",
                    "description": "Bộ dữ liệu giao nhận chặng cuối Cainiao-AI/LaDe (KDD 2024)",
                },
                {
                    "source_name": "openstreetmap",
                    "pipeline_id": "pipeline_2",
                    "source_type": "public_api",
                    "description": "Điểm tiện ích & bưu cục đô thị từ OpenStreetMap Overpass API",
                },
                {
                    "source_name": "weather",
                    "pipeline_id": "pipeline_2",
                    "source_type": "public_api",
                    "description": "Lịch sử thời tiết theo giờ năm 2022 từ Open-Meteo Archive API",
                },
            ],
            ["source_name"],
        )

        # Khối thực thi độc lập 1: Pipeline 1 — Dữ liệu tĩnh LaDe
        if run_pipeline_1:
            try:
                inspect_and_manifest_lade(sample=sample)
                lade_cfg = load_yaml("dataengineer/configs/sources/lade.yaml")
                p1_extractor = LaDeBatchExtractor(lade_cfg, self.contract)
                raw_batches_p1 = p1_extractor.collect(sample=sample)
                p1_outcomes = [self.process_raw_batch(b, refresh_summary=False) for b in raw_batches_p1]
                summary["pipeline_1"] = {"status": "completed", "batches": p1_outcomes}
            except Exception as exc:
                self.logger.exception("Pipeline 1 gặp lỗi nhưng đã được cô lập, không ảnh hưởng Pipeline 2")
                summary["pipeline_1"] = {"status": "failed", "error": str(exc), "batches": []}

        # Khối thực thi độc lập 2: Pipeline 2 — Thu thập dữ liệu bên ngoài (OSM & Open-Meteo)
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
                        p2_outcomes.append(self.process_raw_batch(rb, refresh_summary=False))
                except Exception as exc:
                    self.logger.error("Nguồn %s gặp lỗi nhưng đã cô lập an toàn: %s", col.source_name, exc)
                    p2_errors.append(f"{col.source_name}: {exc}")

            p2_status = "completed" if not p2_errors else ("partial_completed" if p2_outcomes else "failed")
            summary["pipeline_2"] = {"status": p2_status, "batches": p2_outcomes, "errors": p2_errors}

        # Làm mới nguyên tử bảng tổng hợp không gian `source_lade.lade_osm_combined` 1 lần sau khi nạp xong các batch
        self.loader.refresh_lade_osm_combined()

        # Task 8: Trích xuất dữ liệu đầu ra theo 3 chế độ (LaDe thuần, External thuần, Kết hợp)
        selector = DataSelector(self.conn, self.contract)
        summary["selection"] = selector.export_all_modes()
        self.reporter.write_report(f"{execution_id}_master_summary.json", summary)
        return summary

    def close(self) -> None:
        self.conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy trọn gói Multi-Source Data Engineering Pipeline.")
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True, help="Chạy trên dữ liệu mẫu (mặc định)")
    mode.add_argument("--full", action="store_true", default=False, help="Chạy trên toàn bộ dữ liệu gốc")
    args = parser.parse_args()

    runner = MultiSourcePipelineRunner(args.config)
    try:
        res = runner.run_all(sample=not args.full)
        print(
            json.dumps(
                {
                    "execution_id": res["execution_id"],
                    "warehouse_backend": res["warehouse_backend"],
                    "p1_status": res["pipeline_1"]["status"],
                    "p1_batches": len(res["pipeline_1"]["batches"]),
                    "p2_status": res["pipeline_2"]["status"],
                    "p2_batches": len(res["pipeline_2"]["batches"]),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    finally:
        runner.close()


if __name__ == "__main__":
    main()
