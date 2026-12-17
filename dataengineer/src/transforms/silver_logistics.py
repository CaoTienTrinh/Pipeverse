from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

# Empirical + administrative WGS84 bounding boxes for the 5 LaDe cities
_CITY_BBOX_CASE = """
CASE city
    WHEN 'Shanghai'  THEN lng BETWEEN 120.8 AND 122.2 AND lat BETWEEN 30.6 AND 31.9
    WHEN 'Hangzhou'  THEN lng BETWEEN 118.3 AND 121.0 AND lat BETWEEN 29.1 AND 30.7
    WHEN 'Chongqing' THEN lng BETWEEN 105.2 AND 110.3 AND lat BETWEEN 28.1 AND 32.3
    WHEN 'Jilin'     THEN lng BETWEEN 125.5 AND 131.3 AND lat BETWEEN 42.0 AND 45.0
    WHEN 'Yantai'    THEN lng BETWEEN 119.5 AND 122.0 AND lat BETWEEN 36.2 AND 38.5
    ELSE lng BETWEEN -180.0 AND 180.0 AND lat BETWEEN -90.0 AND 90.0
END
"""


def _find_bronze_tables_with_column(
    con: duckdb.DuckDBPyConnection,
    *,
    prefix: str,
    required_column: str,
) -> list[str]:
    rows = con.execute(
        """
        SELECT DISTINCT table_name
        FROM information_schema.columns
        WHERE table_schema = 'bronze'
          AND table_name LIKE ?
          AND column_name = ?
        ORDER BY table_name
        """,
        [f"{prefix}%", required_column],
    ).fetchall()
    return [str(r[0]) for r in rows]


def build_silver_logistics_tables(
    db_path: str | Path,
    *,
    reference_year: int = 2021,
) -> dict[str, Any]:
    """
    Build Silver tables in DuckDB from loaded bronze.delivery_* and bronze.pickup_* tables:
      - silver.delivery_tasks
      - silver.pickup_tasks
      - silver.unified_tasks
    """
    path = Path(db_path).resolve()
    con = duckdb.connect(str(path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS silver")
        delivery_tables = _find_bronze_tables_with_column(
            con, prefix="delivery_", required_column="delivery_time"
        )
        pickup_tables = _find_bronze_tables_with_column(
            con, prefix="pickup_", required_column="pickup_time"
        )

        if not delivery_tables and not pickup_tables:
            raise ValueError(
                "No bronze.delivery_* or bronze.pickup_* city tables found in DuckDB. "
                "Run Phase 1 Bronze sync first."
            )

        # 1. silver.delivery_tasks
        if delivery_tables:
            delivery_union = " UNION ALL ".join(
                f"SELECT * FROM bronze.{t}" for t in delivery_tables
            )
            con.execute(
                f"""
                CREATE OR REPLACE TABLE silver.delivery_tasks AS
                WITH parsed AS (
                    SELECT
                        CAST(order_id AS VARCHAR) AS order_id,
                        'delivery' AS task_type,
                        CAST(city AS VARCHAR) AS city,
                        CAST(region_id AS BIGINT) AS region_id,
                        'delivery:' || CAST(city AS VARCHAR) || ':' || CAST(region_id AS VARCHAR) AS region_key,
                        CAST(courier_id AS BIGINT) AS courier_id,
                        'delivery:' || CAST(city AS VARCHAR) || ':' || CAST(courier_id AS VARCHAR) AS courier_key,
                        CAST(aoi_id AS BIGINT) AS aoi_id,
                        CAST(aoi_type AS INTEGER) AS aoi_type,
                        CAST(lng AS DOUBLE) AS lng,
                        CAST(lat AS DOUBLE) AS lat,
                        TRY_STRPTIME('{reference_year}-' || CAST(accept_time AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS accept_dt,
                        TRY_STRPTIME('{reference_year}-' || CAST(delivery_time AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS finish_dt,
                        CAST(ds AS INTEGER) AS ds
                    FROM ({delivery_union})
                )
                SELECT
                    order_id,
                    task_type,
                    city,
                    region_id,
                    region_key,
                    courier_id,
                    courier_key,
                    aoi_id,
                    aoi_type,
                    lng,
                    lat,
                    accept_dt,
                    finish_dt,
                    CAST(accept_dt AS DATE) AS event_date,
                    CAST(EXTRACT(HOUR FROM accept_dt) AS INTEGER) AS hour_of_day,
                    CAST(EXTRACT(ISODOW FROM accept_dt) AS INTEGER) AS day_of_week,
                    CAST(DATE_DIFF('second', accept_dt, finish_dt) AS DOUBLE) / 60.0 AS duration_min,
                    (
                        accept_dt IS NOT NULL
                        AND finish_dt IS NOT NULL
                        AND DATE_DIFF('second', accept_dt, finish_dt) > 0
                        AND DATE_DIFF('second', accept_dt, finish_dt) <= 86400
                    ) AS is_valid_duration,
                    ({_CITY_BBOX_CASE}) AS is_valid_coord,
                    ROUND(lat / 0.005) * 0.005 AS grid_lat_005,
                    ROUND(lng / 0.005) * 0.005 AS grid_lng_005,
                    ROUND(lat, 3) AS grid_lat_001,
                    ROUND(lng, 3) AS grid_lng_001,
                    ds
                FROM parsed
                """
            )
        else:
            con.execute(
                """
                CREATE OR REPLACE TABLE silver.delivery_tasks (
                    order_id VARCHAR, task_type VARCHAR, city VARCHAR, region_id BIGINT,
                    region_key VARCHAR, courier_id BIGINT, courier_key VARCHAR,
                    aoi_id BIGINT, aoi_type INTEGER, lng DOUBLE, lat DOUBLE,
                    accept_dt TIMESTAMP, finish_dt TIMESTAMP, event_date DATE,
                    hour_of_day INTEGER, day_of_week INTEGER, duration_min DOUBLE,
                    is_valid_duration BOOLEAN, is_valid_coord BOOLEAN,
                    grid_lat_005 DOUBLE, grid_lng_005 DOUBLE,
                    grid_lat_001 DOUBLE, grid_lng_001 DOUBLE, ds INTEGER
                )
                """
            )

        # 2. silver.pickup_tasks
        if pickup_tables:
            pickup_union = " UNION ALL ".join(
                f"SELECT * FROM bronze.{t}" for t in pickup_tables
            )
            con.execute(
                f"""
                CREATE OR REPLACE TABLE silver.pickup_tasks AS
                WITH parsed AS (
                    SELECT
                        CAST(order_id AS VARCHAR) AS order_id,
                        'pickup' AS task_type,
                        CAST(city AS VARCHAR) AS city,
                        CAST(region_id AS BIGINT) AS region_id,
                        'pickup:' || CAST(city AS VARCHAR) || ':' || CAST(region_id AS VARCHAR) AS region_key,
                        CAST(courier_id AS BIGINT) AS courier_id,
                        'pickup:' || CAST(city AS VARCHAR) || ':' || CAST(courier_id AS VARCHAR) AS courier_key,
                        CAST(aoi_id AS BIGINT) AS aoi_id,
                        CAST(aoi_type AS INTEGER) AS aoi_type,
                        CAST(lng AS DOUBLE) AS lng,
                        CAST(lat AS DOUBLE) AS lat,
                        TRY_STRPTIME('{reference_year}-' || CAST(accept_time AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS accept_dt,
                        TRY_STRPTIME('{reference_year}-' || CAST(pickup_time AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS finish_dt,
                        TRY_STRPTIME('{reference_year}-' || CAST(time_window_start AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS tw_start_dt,
                        TRY_STRPTIME('{reference_year}-' || CAST(time_window_end AS VARCHAR), '%Y-%m-%d %H:%M:%S') AS tw_end_dt,
                        CAST(ds AS INTEGER) AS ds
                    FROM ({pickup_union})
                )
                SELECT
                    order_id,
                    task_type,
                    city,
                    region_id,
                    region_key,
                    courier_id,
                    courier_key,
                    aoi_id,
                    aoi_type,
                    lng,
                    lat,
                    accept_dt,
                    finish_dt,
                    tw_start_dt,
                    tw_end_dt,
                    CAST(accept_dt AS DATE) AS event_date,
                    CAST(EXTRACT(HOUR FROM accept_dt) AS INTEGER) AS hour_of_day,
                    CAST(EXTRACT(ISODOW FROM accept_dt) AS INTEGER) AS day_of_week,
                    CAST(DATE_DIFF('second', accept_dt, finish_dt) AS DOUBLE) / 60.0 AS duration_min,
                    (
                        accept_dt IS NOT NULL
                        AND finish_dt IS NOT NULL
                        AND DATE_DIFF('second', accept_dt, finish_dt) > 0
                        AND DATE_DIFF('second', accept_dt, finish_dt) <= 86400
                    ) AS is_valid_duration,
                    CAST(DATE_DIFF('second', tw_start_dt, tw_end_dt) AS DOUBLE) / 60.0 AS window_span_min,
                    CASE
                        WHEN finish_dt IS NULL OR tw_start_dt IS NULL OR tw_end_dt IS NULL THEN 'UNKNOWN'
                        WHEN finish_dt < tw_start_dt THEN 'EARLY'
                        WHEN finish_dt <= tw_end_dt THEN 'IN_WINDOW'
                        ELSE 'LATE'
                    END AS sla_status,
                    (finish_dt IS NOT NULL AND tw_end_dt IS NOT NULL AND finish_dt <= tw_end_dt) AS is_before_deadline,
                    CASE
                        WHEN finish_dt IS NOT NULL AND tw_end_dt IS NOT NULL AND finish_dt > tw_end_dt
                        THEN CAST(DATE_DIFF('second', tw_end_dt, finish_dt) AS DOUBLE) / 60.0
                        ELSE 0.0
                    END AS lateness_min,
                    ({_CITY_BBOX_CASE}) AS is_valid_coord,
                    ROUND(lat / 0.005) * 0.005 AS grid_lat_005,
                    ROUND(lng / 0.005) * 0.005 AS grid_lng_005,
                    ROUND(lat, 3) AS grid_lat_001,
                    ROUND(lng, 3) AS grid_lng_001,
                    ds
                FROM parsed
                """
            )
        else:
            con.execute(
                """
                CREATE OR REPLACE TABLE silver.pickup_tasks (
                    order_id VARCHAR, task_type VARCHAR, city VARCHAR, region_id BIGINT,
                    region_key VARCHAR, courier_id BIGINT, courier_key VARCHAR,
                    aoi_id BIGINT, aoi_type INTEGER, lng DOUBLE, lat DOUBLE,
                    accept_dt TIMESTAMP, finish_dt TIMESTAMP,
                    tw_start_dt TIMESTAMP, tw_end_dt TIMESTAMP,
                    event_date DATE, hour_of_day INTEGER, day_of_week INTEGER,
                    duration_min DOUBLE, is_valid_duration BOOLEAN,
                    window_span_min DOUBLE, sla_status VARCHAR,
                    is_before_deadline BOOLEAN, lateness_min DOUBLE,
                    is_valid_coord BOOLEAN,
                    grid_lat_005 DOUBLE, grid_lng_005 DOUBLE,
                    grid_lat_001 DOUBLE, grid_lng_001 DOUBLE, ds INTEGER
                )
                """
            )

        # 3. silver.unified_tasks
        con.execute(
            """
            CREATE OR REPLACE TABLE silver.unified_tasks AS
            SELECT
                order_id, task_type, city, region_id, region_key,
                courier_id, courier_key, aoi_id, aoi_type, lng, lat,
                accept_dt, finish_dt, event_date, hour_of_day, day_of_week,
                duration_min, is_valid_duration, is_valid_coord,
                grid_lat_005, grid_lng_005, grid_lat_001, grid_lng_001, ds
            FROM silver.delivery_tasks
            UNION ALL
            SELECT
                order_id, task_type, city, region_id, region_key,
                courier_id, courier_key, aoi_id, aoi_type, lng, lat,
                accept_dt, finish_dt, event_date, hour_of_day, day_of_week,
                duration_min, is_valid_duration, is_valid_coord,
                grid_lat_005, grid_lng_005, grid_lat_001, grid_lng_001, ds
            FROM silver.pickup_tasks
            """
        )

        # Gather quality summary metrics
        del_cnt = int(con.execute("SELECT COUNT(*) FROM silver.delivery_tasks").fetchone()[0])
        pck_cnt = int(con.execute("SELECT COUNT(*) FROM silver.pickup_tasks").fetchone()[0])
        invalid_coord = int(
            con.execute(
                "SELECT COUNT(*) FROM silver.unified_tasks WHERE NOT COALESCE(is_valid_coord, FALSE)"
            ).fetchone()[0]
        )
        invalid_dur = int(
            con.execute(
                "SELECT COUNT(*) FROM silver.unified_tasks WHERE NOT COALESCE(is_valid_duration, FALSE)"
            ).fetchone()[0]
        )
        sla_rows = con.execute(
            "SELECT sla_status, COUNT(*) FROM silver.pickup_tasks GROUP BY sla_status"
        ).fetchall()
        sla_breakdown = {str(k): int(v) for k, v in sla_rows}

    finally:
        con.close()

    return {
        "bronze_delivery_tables": delivery_tables,
        "bronze_pickup_tables": pickup_tables,
        "silver_delivery_rows": del_cnt,
        "silver_pickup_rows": pck_cnt,
        "silver_unified_rows": del_cnt + pck_cnt,
        "invalid_coord_flagged": invalid_coord,
        "invalid_duration_flagged": invalid_dur,
        "pickup_sla_breakdown": sla_breakdown,
    }
