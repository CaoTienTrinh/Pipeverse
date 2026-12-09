from __future__ import annotations

import time
from typing import Any, Literal

import duckdb
from fastapi import APIRouter, HTTPException, Query, status

from src.config import get_settings

router = APIRouter(prefix="/api/v1/logistics", tags=["logistics-analytics"])

TaskTypeFilter = Literal["all", "delivery", "pickup"]


def _connect_readonly() -> duckdb.DuckDBPyConnection:
    db_path = get_settings().resolve_duckdb_path()
    if not db_path.exists():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DuckDB warehouse not initialized. Trigger POST /webhooks/build-medallion first.",
        )
    return duckdb.connect(str(db_path), read_only=True)


def _fetch_dicts(
    con: duckdb.DuckDBPyConnection,
    sql: str,
    params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    try:
        cursor = con.execute(sql, params or [])
        cols = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
    except duckdb.CatalogException as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Gold mart table not built yet ({exc}). Trigger POST /webhooks/build-medallion first.",
        ) from exc
    out: list[dict[str, Any]] = []
    for r in rows:
        item: dict[str, Any] = {}
        for k, v in zip(cols, r, strict=True):
            item[k] = v.isoformat() if hasattr(v, "isoformat") else v
        out.append(item)
    return out


def _build_where(
    *,
    city: str | None = None,
    task_type: TaskTypeFilter | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    aoi_type: int | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if city:
        clauses.append("city = ?")
        params.append(city)
    if task_type and task_type != "all":
        clauses.append("task_type = ?")
        params.append(task_type)
    if date_from:
        clauses.append("event_date >= CAST(? AS DATE)")
        params.append(date_from)
    if date_to:
        clauses.append("event_date <= CAST(? AS DATE)")
        params.append(date_to)
    if aoi_type is not None:
        clauses.append("aoi_type = ?")
        params.append(aoi_type)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


# ============================================================================
# BE-13: Phân tích theo thời gian (ngày, giờ, thứ trong tuần)
# ============================================================================
@router.get("/time-trend")
def be13_time_trend(
    city: str | None = Query(default=None),
    task_type: TaskTypeFilter = Query(default="all"),
    date_from: str | None = Query(default=None, description="YYYY-MM-DD"),
    date_to: str | None = Query(default=None, description="YYYY-MM-DD"),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(
        city=city, task_type=task_type, date_from=date_from, date_to=date_to
    )
    con = _connect_readonly()
    try:
        daily = _fetch_dicts(
            con,
            f"""
            SELECT
                event_date,
                SUM(task_count)::BIGINT AS task_count,
                SUM(active_couriers)::BIGINT AS courier_slots,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.time_trends
            {where_sql}
            GROUP BY event_date
            ORDER BY event_date
            """,
            params,
        )
        hourly = _fetch_dicts(
            con,
            f"""
            SELECT
                hour_of_day,
                SUM(task_count)::BIGINT AS task_count,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.time_trends
            {where_sql}
            GROUP BY hour_of_day
            ORDER BY hour_of_day
            """,
            params,
        )
        weekday = _fetch_dicts(
            con,
            f"""
            SELECT
                day_of_week,
                SUM(task_count)::BIGINT AS task_count,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.time_trends
            {where_sql}
            GROUP BY day_of_week
            ORDER BY day_of_week
            """,
            params,
        )
    finally:
        con.close()

    peak_hour = max(hourly, key=lambda x: x["task_count"])["hour_of_day"] if hourly else None
    return {
        "use_case": "BE-13",
        "filters": {"city": city, "task_type": task_type, "date_from": date_from, "date_to": date_to},
        "peak_hour": peak_hour,
        "daily": daily,
        "hourly": hourly,
        "weekday": weekday,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ============================================================================
# BE-14: Phân tích theo khu vực (City / Region / AOI Type)
# ============================================================================
@router.get("/regions")
def be14_regions(
    city: str | None = Query(default=None),
    task_type: TaskTypeFilter = Query(default="all"),
    top_regions: int = Query(default=25, ge=1, le=200),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(city=city, task_type=task_type)
    con = _connect_readonly()
    try:
        by_city = _fetch_dicts(
            con,
            f"""
            SELECT
                city,
                SUM(task_count)::BIGINT AS task_count,
                COUNT(DISTINCT region_key) AS region_count,
                SUM(unique_aois)::BIGINT AS aoi_slots,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min,
                ROUND(AVG(p50_duration_min), 2) AS p50_duration_min
            FROM gold.region_performance
            {where_sql}
            GROUP BY city
            ORDER BY task_count DESC
            """,
            params,
        )
        by_region = _fetch_dicts(
            con,
            f"""
            SELECT
                task_type,
                city,
                region_id,
                region_key,
                SUM(task_count)::BIGINT AS task_count,
                SUM(unique_aois)::BIGINT AS unique_aois,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min,
                ROUND(AVG(p50_duration_min), 2) AS p50_duration_min
            FROM gold.region_performance
            {where_sql}
            GROUP BY task_type, city, region_id, region_key
            ORDER BY task_count DESC
            LIMIT ?
            """,
            [*params, top_regions],
        )
        by_aoi_type = _fetch_dicts(
            con,
            f"""
            SELECT
                aoi_type,
                SUM(task_count)::BIGINT AS task_count,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.region_performance
            {where_sql}
            GROUP BY aoi_type
            ORDER BY task_count DESC
            """,
            params,
        )
    finally:
        con.close()

    return {
        "use_case": "BE-14",
        "filters": {"city": city, "task_type": task_type},
        "by_city": by_city,
        "top_regions": by_region,
        "by_aoi_type": by_aoi_type,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ============================================================================
# BE-15: Phân tích hoạt động Shipper (số lượng tác vụ & thời gian xử lý)
# ============================================================================
@router.get("/couriers")
def be15_couriers(
    city: str | None = Query(default=None),
    task_type: TaskTypeFilter = Query(default="all"),
    limit: int = Query(default=30, ge=1, le=200),
    sort_by: Literal["total_tasks", "tasks_per_active_day", "avg_duration_min"] = Query(
        default="total_tasks"
    ),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(city=city, task_type=task_type)
    order_col = {
        "total_tasks": "total_tasks DESC",
        "tasks_per_active_day": "tasks_per_active_day DESC",
        "avg_duration_min": "avg_duration_min ASC NULLS LAST",
    }[sort_by]

    con = _connect_readonly()
    try:
        summary = _fetch_dicts(
            con,
            f"""
            SELECT
                COUNT(*)::BIGINT AS total_couriers,
                SUM(total_tasks)::BIGINT AS total_tasks,
                ROUND(AVG(total_tasks), 2) AS avg_tasks_per_courier,
                ROUND(QUANTILE_CONT(total_tasks, 0.50), 2) AS median_tasks_per_courier,
                ROUND(AVG(tasks_per_active_day), 2) AS avg_tasks_per_active_day,
                ROUND(AVG(avg_duration_min), 2) AS avg_duration_min,
                ROUND(QUANTILE_CONT(p50_duration_min, 0.50), 2) AS median_p50_duration_min
            FROM gold.courier_metrics
            {where_sql}
            """,
            params,
        )
        leaderboard = _fetch_dicts(
            con,
            f"""
            SELECT
                task_type,
                city,
                courier_id,
                courier_key,
                total_tasks,
                active_days,
                tasks_per_active_day,
                avg_duration_min,
                p50_duration_min,
                p90_duration_min
            FROM gold.courier_metrics
            {where_sql}
            ORDER BY {order_col}
            LIMIT ?
            """,
            [*params, limit],
        )
    finally:
        con.close()

    return {
        "use_case": "BE-15",
        "filters": {"city": city, "task_type": task_type, "sort_by": sort_by},
        "summary": summary[0] if summary else {},
        "couriers": leaderboard,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


def _query_duration_for_mode(
    mode: Literal["delivery", "pickup"],
    *,
    use_case: str,
    city: str | None,
    aoi_type: int | None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sum, params_sum = _build_where(city=city, task_type=mode)
    where_bkt, params_bkt = _build_where(city=city, task_type=mode, aoi_type=aoi_type)

    con = _connect_readonly()
    try:
        by_city = _fetch_dicts(
            con,
            f"""
            SELECT
                city, total_tasks, valid_duration_tasks,
                mean_min, std_min, p25_min, p50_min, p75_min, p90_min, p95_min
            FROM gold.duration_summary
            {where_sum}
            ORDER BY total_tasks DESC
            """,
            params_sum,
        )
        buckets = _fetch_dicts(
            con,
            f"""
            SELECT
                duration_bucket,
                SUM(task_count)::BIGINT AS task_count
            FROM gold.duration_buckets
            {where_bkt}
            GROUP BY duration_bucket
            ORDER BY duration_bucket
            """,
            params_bkt,
        )
        by_hour = _fetch_dicts(
            con,
            f"""
            SELECT
                hour_of_day,
                SUM(task_count)::BIGINT AS task_count,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.time_trends
            {where_sum}
            GROUP BY hour_of_day
            ORDER BY hour_of_day
            """,
            params_sum,
        )
    finally:
        con.close()

    return {
        "use_case": use_case,
        "task_type": mode,
        "filters": {"city": city, "aoi_type": aoi_type},
        "by_city": by_city,
        "distribution_buckets": buckets,
        "by_hour": by_hour,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ============================================================================
# BE-16: Phân tích thời gian giao hàng
# ============================================================================
@router.get("/delivery-duration")
def be16_delivery_duration(
    city: str | None = Query(default=None),
    aoi_type: int | None = Query(default=None),
) -> dict[str, Any]:
    return _query_duration_for_mode(
        "delivery", use_case="BE-16", city=city, aoi_type=aoi_type
    )


# ============================================================================
# BE-17: Phân tích thời gian lấy hàng
# ============================================================================
@router.get("/pickup-duration")
def be17_pickup_duration(
    city: str | None = Query(default=None),
    aoi_type: int | None = Query(default=None),
) -> dict[str, Any]:
    return _query_duration_for_mode(
        "pickup", use_case="BE-17", city=city, aoi_type=aoi_type
    )


# ============================================================================
# BE-18: Phân tích khung giờ lấy hàng (SLA: EARLY / IN_WINDOW / LATE)
# ============================================================================
@router.get("/pickup-sla")
def be18_pickup_sla(
    city: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    aoi_type: int | None = Query(default=None),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(
        city=city, date_from=date_from, date_to=date_to, aoi_type=aoi_type
    )
    con = _connect_readonly()
    try:
        overall = _fetch_dicts(
            con,
            f"""
            SELECT
                SUM(total_pickups)::BIGINT AS total_pickups,
                SUM(early_count)::BIGINT AS early_count,
                SUM(in_window_count)::BIGINT AS in_window_count,
                SUM(late_count)::BIGINT AS late_count,
                ROUND(100.0 * SUM(early_count) / NULLIF(SUM(total_pickups), 0), 2) AS early_pct,
                ROUND(100.0 * SUM(in_window_count) / NULLIF(SUM(total_pickups), 0), 2) AS in_window_pct,
                ROUND(100.0 * SUM(late_count) / NULLIF(SUM(total_pickups), 0), 2) AS late_pct,
                ROUND(100.0 * SUM(before_deadline_count) / NULLIF(SUM(total_pickups), 0), 2) AS before_deadline_sla_pct,
                ROUND(SUM(avg_window_span_min * total_pickups) / NULLIF(SUM(total_pickups), 0), 2) AS avg_window_span_min,
                ROUND(SUM(COALESCE(avg_lateness_when_late_min, 0) * late_count) / NULLIF(SUM(late_count), 0), 2) AS avg_lateness_when_late_min
            FROM gold.pickup_sla
            {where_sql}
            """,
            params,
        )
        by_city = _fetch_dicts(
            con,
            f"""
            SELECT
                city,
                SUM(total_pickups)::BIGINT AS total_pickups,
                ROUND(100.0 * SUM(early_count) / NULLIF(SUM(total_pickups), 0), 2) AS early_pct,
                ROUND(100.0 * SUM(in_window_count) / NULLIF(SUM(total_pickups), 0), 2) AS in_window_pct,
                ROUND(100.0 * SUM(late_count) / NULLIF(SUM(total_pickups), 0), 2) AS late_pct,
                ROUND(100.0 * SUM(before_deadline_count) / NULLIF(SUM(total_pickups), 0), 2) AS before_deadline_sla_pct
            FROM gold.pickup_sla
            {where_sql}
            GROUP BY city
            ORDER BY total_pickups DESC
            """,
            params,
        )
        by_hour = _fetch_dicts(
            con,
            f"""
            SELECT
                hour_of_day,
                SUM(total_pickups)::BIGINT AS total_pickups,
                ROUND(100.0 * SUM(in_window_count) / NULLIF(SUM(total_pickups), 0), 2) AS in_window_pct,
                ROUND(100.0 * SUM(late_count) / NULLIF(SUM(total_pickups), 0), 2) AS late_pct
            FROM gold.pickup_sla
            {where_sql}
            GROUP BY hour_of_day
            ORDER BY hour_of_day
            """,
            params,
        )
    finally:
        con.close()

    return {
        "use_case": "BE-18",
        "filters": {"city": city, "date_from": date_from, "date_to": date_to, "aoi_type": aoi_type},
        "overall": overall[0] if overall else {},
        "by_city": by_city,
        "by_hour": by_hour,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ============================================================================
# BE-19: Phân tích phân bố không gian (Spatial Density Grid & Hotspots)
# ============================================================================
@router.get("/spatial-density")
def be19_spatial_density(
    city: str | None = Query(default=None),
    task_type: TaskTypeFilter = Query(default="all"),
    min_tasks: int = Query(default=1, ge=1),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(city=city, task_type=task_type)
    con = _connect_readonly()
    try:
        cells = _fetch_dicts(
            con,
            f"""
            SELECT
                city,
                grid_lat AS lat,
                grid_lng AS lng,
                SUM(task_count)::BIGINT AS task_count,
                SUM(unique_couriers)::BIGINT AS courier_slots,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min
            FROM gold.spatial_density_grid
            {where_sql}
            GROUP BY city, grid_lat, grid_lng
            HAVING SUM(task_count) >= ?
            ORDER BY task_count DESC
            LIMIT ?
            """,
            [*params, min_tasks, limit],
        )
    finally:
        con.close()

    return {
        "use_case": "BE-19",
        "grid_resolution_deg": 0.005,
        "filters": {"city": city, "task_type": task_type, "min_tasks": min_tasks},
        "cell_count": len(cells),
        "hotspots": cells[:10],
        "cells": cells,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }


# ============================================================================
# BE-20: So sánh hoạt động Giao hàng vs Lấy hàng
# ============================================================================
@router.get("/compare-modes")
def be20_compare_modes(
    city: str | None = Query(default=None),
) -> dict[str, Any]:
    t0 = time.perf_counter()
    where_sql, params = _build_where(city=city)
    con = _connect_readonly()
    try:
        overall = _fetch_dicts(
            con,
            f"""
            WITH agg AS (
                SELECT
                    task_type,
                    SUM(task_count)::BIGINT AS task_count,
                    ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min,
                    ROUND(AVG(p50_duration_min), 2) AS p50_duration_min,
                    ROUND(AVG(p90_duration_min), 2) AS p90_duration_min
                FROM gold.mode_comparison
                {where_sql}
                GROUP BY task_type
            )
            SELECT
                task_type,
                task_count,
                ROUND(100.0 * task_count / NULLIF(SUM(task_count) OVER (), 0), 2) AS share_pct,
                avg_duration_min,
                p50_duration_min,
                p90_duration_min
            FROM agg
            ORDER BY task_type
            """,
            params,
        )
        by_city = _fetch_dicts(
            con,
            f"""
            SELECT
                city,
                task_type,
                SUM(task_count)::BIGINT AS task_count,
                ROUND(SUM(avg_duration_min * task_count) / NULLIF(SUM(task_count), 0), 2) AS avg_duration_min,
                ROUND(AVG(p50_duration_min), 2) AS p50_duration_min
            FROM gold.mode_comparison
            {where_sql}
            GROUP BY city, task_type
            ORDER BY city, task_type
            """,
            params,
        )
        by_hour = _fetch_dicts(
            con,
            f"""
            SELECT
                hour_of_day,
                SUM(CASE WHEN task_type = 'delivery' THEN task_count ELSE 0 END)::BIGINT AS delivery_tasks,
                SUM(CASE WHEN task_type = 'pickup' THEN task_count ELSE 0 END)::BIGINT AS pickup_tasks
            FROM gold.mode_comparison
            {where_sql}
            GROUP BY hour_of_day
            ORDER BY hour_of_day
            """,
            params,
        )
    finally:
        con.close()

    return {
        "use_case": "BE-20",
        "filters": {"city": city},
        "overall": overall,
        "by_city": by_city,
        "by_hour": by_hour,
        "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
