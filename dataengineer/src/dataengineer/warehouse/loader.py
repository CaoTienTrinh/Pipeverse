"""Task 7 — Warehouse Loader, Metadata/Lineage Recorder, and Gold Analytics Refresh (UC1-UC7)."""

from __future__ import annotations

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
    """Initializes schemas/views, loads validated datasets idempotently, and builds Gold marts."""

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
        # Direct idempotent upsert via temporary table for metadata tables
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

    def refresh_dimensions_and_gold_marts(self, *, run_id: str, batch_id: str) -> dict[str, int]:
        """Populate Silver Dimensions (C.4) & Gold Analytics tables (UC1, UC3, UC4, UC5)."""
        sql_refresh = """
        -- 1. Silver Dimension: dim_aoi
        DELETE FROM source_lade.dim_aoi;
        INSERT INTO source_lade.dim_aoi (city_std, aoi_id, region_id, dominant_aoi_type, centroid_lng, centroid_lat, total_orders)
        WITH unified AS (
            SELECT city_std, aoi_id, region_id, aoi_type, lng, lat FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, aoi_id, region_id, aoi_type, lng, lat FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            aoi_id,
            MIN(region_id) AS region_id,
            MIN(aoi_type) AS dominant_aoi_type,
            AVG(lng) AS centroid_lng,
            AVG(lat) AS centroid_lat,
            COUNT(*) AS total_orders
        FROM unified
        GROUP BY city_std, aoi_id;

        -- 2. Silver Dimension: dim_region
        DELETE FROM source_lade.dim_region;
        INSERT INTO source_lade.dim_region (city_std, region_id, distinct_aois, total_orders, centroid_lng, centroid_lat)
        WITH unified AS (
            SELECT city_std, region_id, aoi_id, lng, lat FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, region_id, aoi_id, lng, lat FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            region_id,
            COUNT(DISTINCT aoi_id) AS distinct_aois,
            COUNT(*) AS total_orders,
            AVG(lng) AS centroid_lng,
            AVG(lat) AS centroid_lat
        FROM unified
        GROUP BY city_std, region_id;

        -- 3. Silver Dimension: dim_courier
        DELETE FROM source_lade.dim_courier;
        INSERT INTO source_lade.dim_courier (city_std, courier_id, active_days, first_ds, last_ds, total_delivery_orders, total_pickup_orders)
        WITH unified AS (
            SELECT city_std, courier_id, ds, 1 AS is_deliv, 0 AS is_pick FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, courier_id, ds, 0 AS is_deliv, 1 AS is_pick FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            courier_id,
            COUNT(DISTINCT ds) AS active_days,
            MIN(ds) AS first_ds,
            MAX(ds) AS last_ds,
            SUM(is_deliv) AS total_delivery_orders,
            SUM(is_pick) AS total_pickup_orders
        FROM unified
        GROUP BY city_std, courier_id;

        -- 4. Gold UC1: dataset_profile
        DELETE FROM gold_analytics.dataset_profile;
        INSERT INTO gold_analytics.dataset_profile (
            city_std, task_type, total_orders, distinct_couriers, distinct_regions, distinct_aois,
            min_ds, max_ds, missing_accept_gps_rate, overnight_rollover_rate, median_duration_min, p90_duration_min
        )
        WITH unified AS (
            SELECT city_std, 'delivery' AS task_type, courier_id, region_id, aoi_id, ds,
                   gps_status, is_overnight_rollover, duration_minutes
            FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, 'pickup' AS task_type, courier_id, region_id, aoi_id, ds,
                   gps_status, is_overnight_rollover, duration_minutes
            FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            task_type,
            COUNT(*) AS total_orders,
            COUNT(DISTINCT courier_id) AS distinct_couriers,
            COUNT(DISTINCT region_id) AS distinct_regions,
            COUNT(DISTINCT aoi_id) AS distinct_aois,
            MIN(ds) AS min_ds,
            MAX(ds) AS max_ds,
            AVG(CASE WHEN gps_status = 'MISSING_BY_DESIGN' THEN 1.0 ELSE 0.0 END) AS missing_accept_gps_rate,
            AVG(CASE WHEN is_overnight_rollover THEN 1.0 ELSE 0.0 END) AS overnight_rollover_rate,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_minutes) AS median_duration_min,
            PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY duration_minutes) AS p90_duration_min
        FROM unified
        GROUP BY city_std, task_type;

        -- 5. Gold UC4: agg_region_hourly
        DELETE FROM gold_analytics.agg_region_hourly;
        INSERT INTO gold_analytics.agg_region_hourly (
            city_std, region_id, ds, hour_of_day, task_type,
            orders_accepted, avg_duration_min, median_duration_min, centroid_lng, centroid_lat
        )
        WITH unified AS (
            SELECT city_std, region_id, ds, CAST(EXTRACT(HOUR FROM accept_ts) AS INTEGER) AS hour_of_day,
                   'delivery' AS task_type, duration_minutes, lng, lat
            FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, region_id, ds, CAST(EXTRACT(HOUR FROM accept_ts) AS INTEGER) AS hour_of_day,
                   'pickup' AS task_type, duration_minutes, lng, lat
            FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            region_id,
            ds,
            hour_of_day,
            task_type,
            COUNT(*) AS orders_accepted,
            AVG(duration_minutes) AS avg_duration_min,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_minutes) AS median_duration_min,
            AVG(lng) AS centroid_lng,
            AVG(lat) AS centroid_lat
        FROM unified
        GROUP BY city_std, region_id, ds, hour_of_day, task_type;

        -- 6. Gold UC5: agg_courier_daily
        DELETE FROM gold_analytics.agg_courier_daily;
        INSERT INTO gold_analytics.agg_courier_daily (
            city_std, courier_id, ds, task_type, order_count,
            avg_duration_min, median_duration_min, active_span_hours, est_travel_km
        )
        WITH unified AS (
            SELECT city_std, courier_id, ds, 'delivery' AS task_type,
                   duration_minutes, accept_ts, finish_ts, COALESCE(distance_km, 0.0) AS distance_km
            FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, courier_id, ds, 'pickup' AS task_type,
                   duration_minutes, accept_ts, finish_ts, COALESCE(distance_km, 0.0) AS distance_km
            FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            courier_id,
            ds,
            task_type,
            COUNT(*) AS order_count,
            AVG(duration_minutes) AS avg_duration_min,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_minutes) AS median_duration_min,
            GREATEST(0.1, EXTRACT(EPOCH FROM (MAX(finish_ts) - MIN(accept_ts))) / 3600.0) AS active_span_hours,
            SUM(distance_km) AS est_travel_km
        FROM unified
        GROUP BY city_std, courier_id, ds, task_type;

        -- 7. Gold: agg_aoi_daily
        DELETE FROM gold_analytics.agg_aoi_daily;
        INSERT INTO gold_analytics.agg_aoi_daily (
            city_std, aoi_id, ds, aoi_type, order_count,
            median_duration_min, p90_duration_min, centroid_lng, centroid_lat
        )
        WITH unified AS (
            SELECT city_std, aoi_id, ds, aoi_type, duration_minutes, lng, lat FROM source_lade.delivery_data
            UNION ALL
            SELECT city_std, aoi_id, ds, aoi_type, duration_minutes, lng, lat FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            aoi_id,
            ds,
            MIN(aoi_type) AS aoi_type,
            COUNT(*) AS order_count,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_minutes) AS median_duration_min,
            PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY duration_minutes) AS p90_duration_min,
            AVG(lng) AS centroid_lng,
            AVG(lat) AS centroid_lat
        FROM unified
        GROUP BY city_std, aoi_id, ds;

        -- 8. Gold UC3-B: gold_trajectory_step (Speed, Stop & Signal Gap Detection)
        DELETE FROM gold_analytics.gold_trajectory_step;
        INSERT INTO gold_analytics.gold_trajectory_step (
            postman_id, ds, gps_time_raw, gps_ts, x_local_m, y_local_m,
            dist_m, dt_sec, speed_mps, is_signal_gap, is_speed_jump
        )
        WITH lagged AS (
            SELECT
                postman_id,
                ds,
                gps_time_raw,
                gps_ts,
                x_local_m,
                y_local_m,
                LAG(x_local_m) OVER (PARTITION BY postman_id, ds ORDER BY gps_ts) AS prev_x,
                LAG(y_local_m) OVER (PARTITION BY postman_id, ds ORDER BY gps_ts) AS prev_y,
                LAG(gps_ts) OVER (PARTITION BY postman_id, ds ORDER BY gps_ts) AS prev_ts
            FROM source_lade.courier_trajectory
        ),
        metrics AS (
            SELECT
                postman_id,
                ds,
                gps_time_raw,
                gps_ts,
                x_local_m,
                y_local_m,
                COALESCE(SQRT(POWER(x_local_m - prev_x, 2) + POWER(y_local_m - prev_y, 2)), 0.0) AS dist_m,
                COALESCE(EXTRACT(EPOCH FROM (gps_ts - prev_ts)), 0.0) AS dt_sec
            FROM lagged
        )
        SELECT
            postman_id,
            ds,
            gps_time_raw,
            gps_ts,
            x_local_m,
            y_local_m,
            dist_m,
            dt_sec,
            CASE WHEN dt_sec > 0 THEN dist_m / dt_sec ELSE 0.0 END AS speed_mps,
            (dt_sec > 120.0) AS is_signal_gap,
            (dt_sec > 0 AND (dist_m / dt_sec) > 40.0) AS is_speed_jump
        FROM metrics;
        """
        self.conn.execute_script(sql_refresh)

        counts = {
            "dataset_profile": int(self.conn.query_scalar("SELECT COUNT(*) FROM gold_analytics.dataset_profile") or 0),
            "agg_region_hourly": int(self.conn.query_scalar("SELECT COUNT(*) FROM gold_analytics.agg_region_hourly") or 0),
            "agg_courier_daily": int(self.conn.query_scalar("SELECT COUNT(*) FROM gold_analytics.agg_courier_daily") or 0),
            "agg_aoi_daily": int(self.conn.query_scalar("SELECT COUNT(*) FROM gold_analytics.agg_aoi_daily") or 0),
            "gold_trajectory_step": int(self.conn.query_scalar("SELECT COUNT(*) FROM gold_analytics.gold_trajectory_step") or 0),
        }

        total_lade = int(
            (self.conn.query_scalar("SELECT COUNT(*) FROM source_lade.delivery_data") or 0)
            + (self.conn.query_scalar("SELECT COUNT(*) FROM source_lade.pickup_data") or 0)
        )
        edges = [
            {
                "edge_id": make_deterministic_id("edge", run_id, "source_lade.tasks", target),
                "run_id": run_id,
                "batch_id": batch_id,
                "source_table": "source_lade.delivery_data+pickup_data",
                "target_table": f"gold_analytics.{target}",
                "transformation": "SQL_AGGREGATION_GOLD",
                "rows_in": total_lade,
                "rows_out": out_cnt,
            }
            for target, out_cnt in counts.items()
            if target != "gold_trajectory_step"
        ]
        self.record_metadata_rows("lineage_edge", edges, ["edge_id"])
        return counts
