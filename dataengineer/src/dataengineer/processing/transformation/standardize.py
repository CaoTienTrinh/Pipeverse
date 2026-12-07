"""Task 5 — Format standardization: dual raw/2022 timestamps, nullable-by-design GPS flags, and road speeds."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .convert import haversine_km, parse_wkt_linestring_3857


def parse_lade_timestamps(raw_series: pd.Series, ref_year: int = 2022) -> pd.Series:
    s = raw_series.astype("string").str.strip()
    has_year = s.str.match(r"^\d{4}-\d{2}-\d{2}")
    prefixed = s.where(has_year.fillna(False), f"{ref_year}-" + s)
    return pd.to_datetime(prefixed, format="%Y-%m-%d %H:%M:%S", errors="coerce")


def transform_delivery_or_pickup(
    df: pd.DataFrame,
    *,
    task_type: str,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    ref_year = int(contract.get("execution_governance", {}).get("ref_year", 2022))
    work = df.copy()

    work["order_id"] = work["order_id"].astype(str).str.strip()
    work["ds"] = work["ds"].astype(str).str.strip().str.zfill(4)
    for col in ("region_id", "courier_id", "aoi_id", "aoi_type"):
        work[col] = pd.to_numeric(work[col], errors="coerce").astype("Int64")
    for col in ("lng", "lat", "accept_gps_lng", "accept_gps_lat", "finish_gps_lng", "finish_gps_lat"):
        if col in work.columns:
            work[col] = pd.to_numeric(work[col], errors="coerce")
        else:
            work[col] = np.nan

    work["accept_ts"] = parse_lade_timestamps(work["accept_time_raw"], ref_year=ref_year)
    work["finish_ts"] = parse_lade_timestamps(work["finish_time_raw"], ref_year=ref_year)

    bad_ts = work["accept_ts"].isna() | work["finish_ts"].isna() | work["city_std"].isna()
    rejected = work.loc[bad_ts].copy()
    if not rejected.empty:
        rejected["_reject_reason"] = "UNPARSEABLE_TIMESTAMP_OR_CITY"
    work = work.loc[~bad_ts].copy()

    if work.empty:
        return work, rejected

    # Preserve nullable-by-design GPS fields truthfully (CRISP-ML(Q) Phase 1 §A5 & C2)
    work["has_accept_gps"] = work["accept_gps_lng"].notna() & work["accept_gps_lat"].notna()
    work["has_finish_gps"] = work["finish_gps_lng"].notna() & work["finish_gps_lat"].notna()
    work["duration_minutes"] = ((work["finish_ts"] - work["accept_ts"]).dt.total_seconds() / 60.0).round(2)
    work["is_overnight_rollover"] = work["duration_minutes"] > 1440.0

    dist = pd.Series(np.nan, index=work.index, dtype=float)
    has_acc = work["has_accept_gps"]
    if has_acc.any():
        dist.loc[has_acc] = np.round(
            haversine_km(
                work.loc[has_acc, "accept_gps_lng"],
                work.loc[has_acc, "accept_gps_lat"],
                work.loc[has_acc, "lng"],
                work.loc[has_acc, "lat"],
            ),
            3,
        )
    work["distance_km"] = dist
    work["batch_id"] = batch_id
    work["source_file"] = source_file

    if task_type == "pickup":
        work["time_window_start_ts"] = parse_lade_timestamps(
            work.get("time_window_start_raw", pd.Series(pd.NA, index=work.index)), ref_year=ref_year
        )
        work["time_window_end_ts"] = parse_lade_timestamps(
            work.get("time_window_end_raw", pd.Series(pd.NA, index=work.index)), ref_year=ref_year
        )
        work["sla_buffer_minutes"] = (
            (work["time_window_end_ts"] - work["finish_ts"]).dt.total_seconds() / 60.0
        ).round(2)
        work["is_sla_breached"] = (
            work["time_window_end_ts"].notna() & (work["finish_ts"] > work["time_window_end_ts"])
        )
        cols = [
            "city_std", "order_id", "region_id", "courier_id", "aoi_id", "aoi_type",
            "lng", "lat", "accept_time_raw", "finish_time_raw",
            "time_window_start_raw", "time_window_end_raw",
            "accept_ts", "finish_ts", "time_window_start_ts", "time_window_end_ts",
            "accept_gps_lng", "accept_gps_lat", "finish_gps_lng", "finish_gps_lat",
            "ds", "duration_minutes", "sla_buffer_minutes", "is_sla_breached",
            "distance_km", "has_accept_gps", "has_finish_gps", "is_overnight_rollover",
            "batch_id", "source_file",
        ]
    else:
        cols = [
            "city_std", "order_id", "region_id", "courier_id", "aoi_id", "aoi_type",
            "lng", "lat", "accept_time_raw", "finish_time_raw",
            "accept_ts", "finish_ts",
            "accept_gps_lng", "accept_gps_lat", "finish_gps_lng", "finish_gps_lat",
            "ds", "duration_minutes", "distance_km",
            "has_accept_gps", "has_finish_gps", "is_overnight_rollover",
            "batch_id", "source_file",
        ]

    return work[cols].reset_index(drop=True), rejected


def transform_road_network(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    speed_map = contract.get("road_fclass_speeds_kmh", {})
    default_speed = float(speed_map.get("default", 25.0))
    work = df.copy()

    work["osm_id"] = pd.to_numeric(work["osm_id"], errors="coerce").astype("Int64")
    work["code"] = pd.to_numeric(work.get("code"), errors="coerce").astype("Int64")
    work["layer"] = pd.to_numeric(work.get("layer"), errors="coerce").fillna(0).astype("Int64")
    work["fclass"] = work["fclass"].astype(str).str.strip().str.lower()
    work["has_name"] = work.get("name", pd.Series(pd.NA, index=work.index)).notna()
    work["has_ref"] = work.get("ref", pd.Series(pd.NA, index=work.index)).notna()
    work["assumed_speed_kmh"] = work["fclass"].map(speed_map).fillna(default_speed).astype(float)

    parsed_geom = work["geometry"].apply(parse_wkt_linestring_3857)
    bad_mask = parsed_geom.isna() | work["city_std"].isna() | work["osm_id"].isna()
    rejected = work.loc[bad_mask].copy()
    if not rejected.empty:
        rejected["_reject_reason"] = "INVALID_ROAD_WKT_OR_CITY"
    work = work.loc[~bad_mask].copy()
    valid_geom = parsed_geom.loc[~bad_mask].tolist()

    if work.empty:
        return work, rejected

    lengths, s_lng, s_lat, e_lng, e_lat = zip(*valid_geom)
    work["length_m"] = list(lengths)
    work["start_lng_wgs84"] = list(s_lng)
    work["start_lat_wgs84"] = list(s_lat)
    work["end_lng_wgs84"] = list(e_lng)
    work["end_lat_wgs84"] = list(e_lat)
    work["travel_time_sec"] = np.round(work["length_m"] / (work["assumed_speed_kmh"] / 3.6), 2)
    work["geometry_wkt_3857"] = work["geometry"].astype(str)
    work["batch_id"] = batch_id
    work["source_file"] = source_file

    cols = [
        "city_std", "osm_id", "code", "fclass", "has_name", "has_ref",
        "oneway", "layer", "bridge", "tunnel", "assumed_speed_kmh",
        "length_m", "travel_time_sec",
        "start_lng_wgs84", "start_lat_wgs84", "end_lng_wgs84", "end_lat_wgs84",
        "geometry_wkt_3857", "batch_id", "source_file",
    ]
    for c in cols:
        if c not in work.columns:
            work[c] = None
    return work[cols].reset_index(drop=True), rejected


def transform_trajectory(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    ref_year = int(contract.get("execution_governance", {}).get("ref_year", 2022))
    work = df.copy()
    work["postman_id"] = work["postman_id"].astype(str).str.strip()
    work["ds"] = work["ds"].astype(str).str.strip()
    work["gps_ts"] = parse_lade_timestamps(work["gps_time_raw"], ref_year=ref_year)
    work["x_local_m"] = pd.to_numeric(work["x_local_m"], errors="coerce")
    work["y_local_m"] = pd.to_numeric(work["y_local_m"], errors="coerce")

    bad = work["gps_ts"].isna() | work["x_local_m"].isna() | work["y_local_m"].isna()
    rejected = work.loc[bad].copy()
    if not rejected.empty:
        rejected["_reject_reason"] = "INVALID_TRAJECTORY_TS_OR_COORD"
    work = work.loc[~bad].copy()
    work["batch_id"] = batch_id
    work["source_file"] = source_file
    cols = ["postman_id", "ds", "gps_time_raw", "gps_ts", "x_local_m", "y_local_m", "batch_id", "source_file"]
    return work[cols].reset_index(drop=True), rejected


def transform_openstreetmap(df: pd.DataFrame, *, batch_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    work = df.copy()
    work["osm_type"] = work["osm_type"].astype(str).str.strip().str.lower()
    work["osm_id"] = pd.to_numeric(work["osm_id"], errors="coerce").astype("Int64")
    work["lat"] = pd.to_numeric(work["lat"], errors="coerce")
    work["lng"] = pd.to_numeric(work["lng"], errors="coerce")
    work["category"] = work["category"].astype(str).str.strip().str.lower()
    if "place_name" not in work.columns:
        work["place_name"] = None
    if "subcategory" not in work.columns:
        work["subcategory"] = None
    bad = work["osm_id"].isna() | work["lat"].isna() | work["lng"].isna() | work["city_std"].isna()
    rej = work.loc[bad].copy()
    work = work.loc[~bad].copy()
    work["batch_id"] = batch_id
    work["source_name"] = "openstreetmap"
    cols = [
        "osm_type", "osm_id", "city_std", "lat", "lng",
        "place_name", "category", "subcategory", "batch_id", "source_name",
    ]
    return work[cols].reset_index(drop=True), rej


def transform_weather(df: pd.DataFrame, *, batch_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    work = df.copy()
    work["obs_time"] = pd.to_datetime(work["obs_time"], errors="coerce")
    work["temperature_c"] = pd.to_numeric(work["temperature_c"], errors="coerce")
    work["humidity_pct"] = pd.to_numeric(work.get("humidity_pct"), errors="coerce")
    work["precipitation_mm"] = pd.to_numeric(work["precipitation_mm"], errors="coerce").fillna(0.0)
    work["wind_speed_kmh"] = pd.to_numeric(work.get("wind_speed_kmh"), errors="coerce")

    bad = work["obs_time"].isna() | work["temperature_c"].isna() | work["city_std"].isna()
    rej = work.loc[bad].copy()
    work = work.loc[~bad].copy()
    work["ds"] = work["obs_time"].dt.strftime("%m%d")
    work["obs_hour"] = work["obs_time"].dt.hour.astype(int)
    work["is_rainy"] = work["precipitation_mm"] > 0.2
    work["batch_id"] = batch_id
    work["source_name"] = "weather"
    cols = [
        "city_std", "obs_time", "ds", "obs_hour",
        "temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh",
        "is_rainy", "batch_id", "source_name",
    ]
    return work[cols].reset_index(drop=True), rej
