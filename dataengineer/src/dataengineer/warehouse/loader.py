"""Task 7 — Warehouse Loader & Metadata Recorder (docs/dataengineer-docs.md §9, AC-08, AC-14)."""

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

DDL_FILES = [
    "dataengineer/sql/ddl/01_schemas.sql",
    "dataengineer/sql/ddl/02_lade_tables.sql",
    "dataengineer/sql/ddl/03_external_tables.sql",
    "dataengineer/sql/ddl/04_metadata_tables.sql",
    "dataengineer/sql/ddl/05_staging_tables.sql",
]

VIEW_FILES = [
    "dataengineer/sql/views/lade_osm_combined.sql",
    "dataengineer/sql/views/lade_weather_combined.sql",
]


class WarehouseLoader:
    """Initializes 4-schema Warehouse + Combined Views and loads validated batches idempotently."""

    def __init__(self, connection: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = connection
        self.contract = contract
        self.logger = get_logger("warehouse.loader")
        self.reporter = QualityReporter(contract)

    def initialize_schema(self) -> None:
        for ddl in DDL_FILES:
            self.conn.execute_sql_file(ddl)
        for view in VIEW_FILES:
            self.conn.execute_sql_file(view)

    def load_validated_batch(
        self,
        df: pd.DataFrame,
        *,
        batch_id: str,
        target_schema: str,
        target_table: str,
        pk_cols: list[str],
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        stats = self.conn.upsert_dataframe(
            df,
            target_schema=target_schema,
            target_table=target_table,
            pk_cols=pk_cols,
            staging_table=f"stg_{target_table}",
        )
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
            "Loaded %s.%s [batch=%s]: inserted=%d, updated=%d, total=%d",
            target_schema,
            target_table,
            batch_id,
            stats["inserted"],
            stats["updated"],
            stats["total_after"],
        )
        return report

    def record_metadata_rows(self, table_name: str, rows: list[dict[str, Any]], pk_cols: list[str]) -> None:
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
        now_iso = datetime.now(timezone.utc).isoformat()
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
