# Mục đích: Task 7 — Khởi tạo 4 schema của Database/Warehouse, nạp batch chống trùng lặp và làm mới bảng tổng hợp (AC-08, AC-10, AC-14).

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Any

import pandas as pd

from dataengineer.common.logger import get_logger
from dataengineer.processing.transformation.identifiers import make_deterministic_id
from dataengineer.quality.reports import QualityReporter
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.load_report import build_load_report

# Danh sách các file DDL khởi tạo 4 schema (`staging`, `source_lade`, `source_external`, `metadata`)
DDL_FILES = [
    "dataengineer/sql/ddl/01_schemas.sql",
    "dataengineer/sql/ddl/02_lade_tables.sql",
    "dataengineer/sql/ddl/03_external_tables.sql",
    "dataengineer/sql/ddl/04_metadata_tables.sql",
    "dataengineer/sql/ddl/05_staging_tables.sql",
]

# Danh sách các View & Bảng tổng hợp phục vụ Data Selection và Backend API (AC-12)
VIEW_FILES = [
    "dataengineer/sql/views/lade_osm_combined.sql",
    "dataengineer/sql/views/lade_weather_combined.sql",
    "dataengineer/sql/views/vw_daily_city_kpi.sql",
]

# Các bảng nguồn khi thay đổi sẽ cần làm mới bảng tổng hợp không gian `source_lade.lade_osm_combined`
_OSM_SUMMARY_SOURCE_TABLES = {"delivery_data", "pickup_data", "geographic_data"}


class WarehouseLoader:
    # Quản lý khởi tạo cấu trúc cơ sở dữ liệu, nạp dữ liệu chống trùng lặp (Idempotent Upsert) và làm mới bảng tổng hợp

    def __init__(self, connection: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = connection
        self.contract = contract
        self.logger = get_logger("warehouse.loader")
        self.reporter = QualityReporter(contract)

    def _drop_legacy_osm_view_if_needed(self) -> None:
        # Nếu database cũ đang lưu `source_lade.lade_osm_combined` dạng VIEW, gỡ bỏ để nâng cấp thành bảng tổng hợp vật lý
        check_df = self.conn.query_df(
            """
            SELECT table_type
            FROM information_schema.tables
            WHERE table_schema = 'source_lade' AND table_name = 'lade_osm_combined'
            """
        )
        if not check_df.empty and str(check_df.iloc[0]["table_type"]).upper() == "VIEW":
            self.conn.execute_script("DROP VIEW IF EXISTS source_lade.lade_osm_combined;")

    def initialize_schema(self) -> None:
        # Chạy toàn bộ script DDL và View/bảng tổng hợp theo đúng thứ tự phụ thuộc
        for ddl in DDL_FILES:
            self.conn.execute_sql_file(ddl)
        self._drop_legacy_osm_view_if_needed()
        for view in VIEW_FILES:
            self.conn.execute_sql_file(view)

    def refresh_lade_osm_combined(self) -> int:
        # Làm mới nguyên tử bảng tổng hợp không gian `source_lade.lade_osm_combined` để Backend query < 5ms
        if self.conn.backend == "postgresql" and self.conn.pg_engine is not None:
            from sqlalchemy import text

            with self.conn.pg_engine.begin() as c:
                c.execute(text("DELETE FROM source_lade.lade_osm_combined"))
                c.execute(
                    text(
                        "INSERT INTO source_lade.lade_osm_combined "
                        "SELECT * FROM source_lade.vw_lade_osm_combined_src"
                    )
                )
        elif self.conn.duck_con is not None:
            self.conn.duck_con.execute("BEGIN TRANSACTION;")
            try:
                self.conn.duck_con.execute("DELETE FROM source_lade.lade_osm_combined;")
                self.conn.duck_con.execute(
                    "INSERT INTO source_lade.lade_osm_combined "
                    "SELECT * FROM source_lade.vw_lade_osm_combined_src;"
                )
                self.conn.duck_con.execute("COMMIT;")
            except Exception:
                self.conn.duck_con.execute("ROLLBACK;")
                raise

        total = int(self.conn.query_scalar("SELECT COUNT(*) FROM source_lade.lade_osm_combined") or 0)
        self.logger.info("Đã làm mới bảng tổng hợp vật lý source_lade.lade_osm_combined: %d cụm AOI", total)
        return total

    def load_validated_batch(
        self,
        df: pd.DataFrame,
        *,
        batch_id: str,
        target_schema: str,
        target_table: str,
        pk_cols: list[str],
        refresh_summary: bool = False,
    ) -> dict[str, Any]:
        # Nạp tập dữ liệu đã đạt chuẩn vào bảng đích và xuất file báo cáo `<batch_id>_load_report.json`
        t0 = time.perf_counter()
        stats = self.conn.upsert_dataframe(
            df,
            target_schema=target_schema,
            target_table=target_table,
            pk_cols=pk_cols,
            staging_table=f"stg_{target_table}",
        )
        if refresh_summary and target_table in _OSM_SUMMARY_SOURCE_TABLES:
            self.refresh_lade_osm_combined()

        dur_ms = (time.perf_counter() - t0) * 1000.0
        report = build_load_report(
            batch_id=batch_id,
            target_schema=target_schema,
            target_table=target_table,
            backend=self.conn.backend,
            stats=stats,
            duration_ms=dur_ms,
        )
        self.reporter.write_report(f"{batch_id}_load_report.json", report)
        self.logger.info(
            "Đã nạp %s.%s [batch=%s]: thêm_mới=%d, cập_nhật=%d, tổng_bảng=%d",
            target_schema,
            target_table,
            batch_id,
            stats["inserted"],
            stats["updated"],
            stats["total_after"],
        )
        return report

    def record_metadata_rows(self, table_name: str, rows: list[dict[str, Any]], pk_cols: list[str]) -> None:
        # Ghi hoặc cập nhật thông tin quản trị vào các bảng thuộc schema `metadata`
        if not rows:
            return
        df = pd.DataFrame(rows)
        cols = list(df.columns)
        col_list = ", ".join(cols)
        pk_list = ", ".join(pk_cols)
        non_pk = [c for c in cols if c not in pk_cols]
        conflict = "DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in non_pk) if non_pk else "DO NOTHING"

        if self.conn.backend == "postgresql" and self.conn.pg_engine is not None:
            from sqlalchemy import text

            with self.conn.pg_engine.begin() as c:
                df.to_sql("_tmp_meta", c, schema="staging", if_exists="replace", index=False)
                c.execute(
                    text(
                        f"INSERT INTO metadata.{table_name} ({col_list}) "
                        f"SELECT {col_list} FROM staging._tmp_meta ON CONFLICT ({pk_list}) {conflict}"
                    )
                )
        elif self.conn.duck_con is not None:
            self.conn.duck_con.register("_meta_df", df)
            self.conn.duck_con.execute(
                f"INSERT INTO metadata.{table_name} ({col_list}) "
                f"SELECT {col_list} FROM _meta_df ON CONFLICT ({pk_list}) {conflict};"
            )
            self.conn.duck_con.unregister("_meta_df")

    def log_ingestion_event(self, *, batch_id: str, stage: str, level: str, message: str) -> None:
        # Ghi nhật ký sự kiện xử lý vào bảng `metadata.ingestion_logs`
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        log_id = make_deterministic_id("log", batch_id, stage, level, message)
        self.record_metadata_rows(
            "ingestion_logs",
            [
                {
                    "log_id": log_id,
                    "batch_id": batch_id,
                    "stage": stage,
                    "level": level,
                    "message": message,
                    "logged_at": now_iso,
                }
            ],
            ["log_id"],
        )
