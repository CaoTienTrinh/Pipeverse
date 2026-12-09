from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb


def build_gold_logistics_marts(db_path: str | Path) -> dict[str, Any]:
    """
    Materialize 7 Gold analytical marts in DuckDB for sub-15ms BE-13..BE-20 API serving:
      - gold.time_trends (BE-13)
      - gold.region_performance (BE-14)
      - gold.courier_metrics (BE-15)
      - gold.duration_buckets & gold.duration_summary (BE-16, BE-17)
      - gold.pickup_sla (BE-18)
      - gold.spatial_density_grid (BE-19)
      - gold.mode_comparison (BE-20)
    """
    path = Path(db_path).resolve()
    con = duckdb.connect(str(path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS gold")

        # 1. BE-13: gold.time_trends
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.time_trends AS
            SELECT
                task_type,
                city,
                event_date,
                day_of_week,
                hour_of_day,
                COUNT(*) AS task_count,
                COUNT(DISTINCT courier_key) AS active_couriers,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_duration_min
            FROM silver.unified_tasks
            WHERE event_date IS NOT NULL
            GROUP BY task_type, city, event_date, day_of_week, hour_of_day
            """
        )

        # 2. BE-14: gold.region_performance
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.region_performance AS
            SELECT
                task_type,
                city,
                region_id,
                region_key,
                aoi_type,
                COUNT(*) AS task_count,
                COUNT(DISTINCT aoi_id) AS unique_aois,
                COUNT(DISTINCT courier_key) AS active_couriers,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.90), 2) AS p90_duration_min
            FROM silver.unified_tasks
            GROUP BY task_type, city, region_id, region_key, aoi_type
            """
        )

        # 3. BE-15: gold.courier_metrics
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.courier_metrics AS
            SELECT
                task_type,
                city,
                courier_id,
                courier_key,
                COUNT(*) AS total_tasks,
                COUNT(DISTINCT event_date) AS active_days,
                ROUND(CAST(COUNT(*) AS DOUBLE) / GREATEST(1, COUNT(DISTINCT event_date)), 2) AS tasks_per_active_day,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.90), 2) AS p90_duration_min,
                ROUND(MIN(CASE WHEN is_valid_duration THEN duration_min END), 2) AS min_duration_min,
                ROUND(MAX(CASE WHEN is_valid_duration THEN duration_min END), 2) AS max_duration_min
            FROM silver.unified_tasks
            GROUP BY task_type, city, courier_id, courier_key
            """
        )

        # 4. BE-16 & BE-17: gold.duration_buckets & gold.duration_summary
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.duration_buckets AS
            WITH bucketed AS (
                SELECT
                    task_type,
                    city,
                    hour_of_day,
                    aoi_type,
                    duration_min,
                    CASE
                        WHEN duration_min <= 0 THEN '0_invalid_or_zero'
                        WHEN duration_min <= 15 THEN '1_0_15m'
                        WHEN duration_min <= 30 THEN '2_15_30m'
                        WHEN duration_min <= 60 THEN '3_30_60m'
                        WHEN duration_min <= 120 THEN '4_1_2h'
                        WHEN duration_min <= 240 THEN '5_2_4h'
                        WHEN duration_min <= 480 THEN '6_4_8h'
                        WHEN duration_min <= 1440 THEN '7_8_24h'
                        ELSE '8_over_24h'
                    END AS duration_bucket
                FROM silver.unified_tasks
                WHERE duration_min IS NOT NULL
            )
            SELECT
                task_type,
                city,
                hour_of_day,
                aoi_type,
                duration_bucket,
                COUNT(*) AS task_count
            FROM bucketed
            GROUP BY task_type, city, hour_of_day, aoi_type, duration_bucket
            """
        )

        con.execute(
            """
            CREATE OR REPLACE TABLE gold.duration_summary AS
            SELECT
                task_type,
                city,
                COUNT(*) AS total_tasks,
                SUM(CASE WHEN is_valid_duration THEN 1 ELSE 0 END) AS valid_duration_tasks,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS mean_min,
                ROUND(STDDEV_SAMP(CASE WHEN is_valid_duration THEN duration_min END), 2) AS std_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.25), 2) AS p25_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.75), 2) AS p75_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.90), 2) AS p90_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.95), 2) AS p95_min
            FROM silver.unified_tasks
            GROUP BY task_type, city
            """
        )

        # 5. BE-18: gold.pickup_sla
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.pickup_sla AS
            SELECT
                city,
                region_id,
                event_date,
                hour_of_day,
                aoi_type,
                COUNT(*) AS total_pickups,
                SUM(CASE WHEN sla_status = 'EARLY' THEN 1 ELSE 0 END) AS early_count,
                SUM(CASE WHEN sla_status = 'IN_WINDOW' THEN 1 ELSE 0 END) AS in_window_count,
                SUM(CASE WHEN sla_status = 'LATE' THEN 1 ELSE 0 END) AS late_count,
                SUM(CASE WHEN is_before_deadline THEN 1 ELSE 0 END) AS before_deadline_count,
                ROUND(AVG(window_span_min), 2) AS avg_window_span_min,
                ROUND(AVG(CASE WHEN sla_status = 'LATE' THEN lateness_min END), 2) AS avg_lateness_when_late_min
            FROM silver.pickup_tasks
            WHERE event_date IS NOT NULL
            GROUP BY city, region_id, event_date, hour_of_day, aoi_type
            """
        )

        # 6. BE-19: gold.spatial_density_grid (only valid coordinates within City BBox)
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.spatial_density_grid AS
            SELECT
                task_type,
                city,
                grid_lat_005 AS grid_lat,
                grid_lng_005 AS grid_lng,
                COUNT(*) AS task_count,
                COUNT(DISTINCT courier_key) AS unique_couriers,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_duration_min
            FROM silver.unified_tasks
            WHERE is_valid_coord = TRUE
            GROUP BY task_type, city, grid_lat_005, grid_lng_005
            """
        )

        # 7. BE-20: gold.mode_comparison
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.mode_comparison AS
            SELECT
                city,
                task_type,
                hour_of_day,
                aoi_type,
                COUNT(*) AS task_count,
                COUNT(DISTINCT courier_key) AS active_couriers,
                ROUND(AVG(CASE WHEN is_valid_duration THEN duration_min END), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.50), 2) AS p50_duration_min,
                ROUND(QUANTILE_CONT(CASE WHEN is_valid_duration THEN duration_min END, 0.90), 2) AS p90_duration_min
            FROM silver.unified_tasks
            GROUP BY city, task_type, hour_of_day, aoi_type
            """
        )

        con.execute("CHECKPOINT")

        mart_names = [
            "gold.time_trends",
            "gold.region_performance",
            "gold.courier_metrics",
            "gold.duration_buckets",
            "gold.duration_summary",
            "gold.pickup_sla",
            "gold.spatial_density_grid",
            "gold.mode_comparison",
        ]
        counts = {
            name: int(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            for name in mart_names
        }
    finally:
        con.close()

    return {
        "marts_built": len(counts),
        "mart_row_counts": counts,
    }
