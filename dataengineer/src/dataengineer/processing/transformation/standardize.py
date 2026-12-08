# Mục đích: Chuẩn hóa kiểu dữ liệu, ngày chuẩn SQL DATE (`order_date`, `obs_date`, `traj_date`),
# thời gian TIMESTAMPTZ múi giờ Asia/Shanghai (+08:00, năm 2022 theo KDD'24), cờ khuyết GPS và thuộc tính đường bộ.

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .convert import haversine_km, parse_wkt_linestring_3857


def parse_lade_timestamps(
    raw_series: pd.Series,
    ref_year: int = 2022,
    tz: str = "Asia/Shanghai",
) -> pd.Series:
    # Gắn năm thu thập 2022 và múi giờ chuẩn Asia/Shanghai (+08:00) để tạo cột TIMESTAMPTZ thống nhất
    s = raw_series.astype("string").str.strip()
    has_year = s.str.match(r"^\d{4}-\d{2}-\d{2}")
    prefixed = s.where(has_year.fillna(False), f"{ref_year}-" + s)
    parsed = pd.to_datetime(prefixed, errors="coerce")
    if parsed.dt.tz is None:
        return parsed.dt.tz_localize(tz)
    return parsed.dt.tz_convert(tz)


def parse_lade_dates(raw_ds: pd.Series | None, fallback_ts: pd.Series, ref_year: int = 2022) -> pd.Series:
    # Chuyển mã ngày `ds` gốc (vd: '0601' hoặc '321') sang kiểu ngày chuẩn SQL DATE (vd: 2022-06-01)
    if raw_ds is None:
        return fallback_ts.dt.date
    s = raw_ds.astype("string").str.strip()
    has_iso = s.str.match(r"^\d{4}-\d{2}-\d{2}$").fillna(False)
    padded = s.str.zfill(4)
    built = f"{ref_year}-" + padded.str.slice(0, 2) + "-" + padded.str.slice(2, 4)
    candidates = s.where(has_iso, built)
    parsed = pd.to_datetime(candidates, format="%Y-%m-%d", errors="coerce")
    fallback_dates = pd.to_datetime(fallback_ts.dt.strftime("%Y-%m-%d"), errors="coerce")
    return parsed.fillna(fallback_dates).dt.date


def transform_delivery_or_pickup(
    df: pd.DataFrame,
    *,
    task_type: str,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    gov = contract.get("execution_governance", {})
    ref_year = int(gov.get("ref_year", 2022))
    tz = str(gov.get("timezone", "Asia/Shanghai"))
    work = df.copy()

    done_time_col = "pickup_time" if task_type == "pickup" else "delivery_time"
    done_lng_col = "pickup_gps_lng" if task_type == "pickup" else "delivery_gps_lng"
    done_lat_col = "pickup_gps_lat" if task_type == "pickup" else "delivery_gps_lat"
    has_done_gps_col = "has_pickup_gps" if task_type == "pickup" else "has_delivery_gps"

    # Bước 1: Chuẩn hóa kiểu định danh và tọa độ
    work["order_id"] = work["order_id"].astype(str).str.strip()
    for col in ("region_id", "courier_id", "aoi_id", "aoi_type"):
        work[col] = pd.to_numeric(work[col], errors="coerce").astype("Int64")
    for col in ("lng", "lat", "accept_gps_lng", "accept_gps_lat", done_lng_col, done_lat_col):
        work[col] = pd.to_numeric(work[col], errors="coerce") if col in work.columns else np.nan

    # Bước 2: Chuyển thời gian sang TIMESTAMPTZ (+08:00 Asia/Shanghai) và chuyển `ds` sang `order_date` kiểu DATE
    work["accept_time"] = parse_lade_timestamps(work["accept_time"], ref_year=ref_year, tz=tz)
    work[done_time_col] = parse_lade_timestamps(work[done_time_col], ref_year=ref_year, tz=tz)
    work["order_date"] = parse_lade_dates(work.get("ds"), work["accept_time"], ref_year=ref_year)

    bad_ts = work["accept_time"].isna() | work[done_time_col].isna() | work["city_std"].isna() | pd.isna(work["order_date"])
    rejected = work.loc[bad_ts].copy()
    if not rejected.empty:
        rejected["_reject_reason"] = "UNPARSEABLE_TIMESTAMP_OR_CITY"
    work = work.loc[~bad_ts].copy()

    if work.empty:
        return work, rejected

    # Bước 3: Bảo toàn NULL cho GPS bị khuyết tự nhiên (nullable by design), đánh dấu cờ boolean và tính khoảng cách / thời lượng
    work["has_accept_gps"] = work["accept_gps_lng"].notna() & work["accept_gps_lat"].notna()
    work[has_done_gps_col] = work[done_lng_col].notna() & work[done_lat_col].notna()
    work["duration_minutes"] = ((work[done_time_col] - work["accept_time"]).dt.total_seconds() / 60.0).round(2)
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

    # Bước 4: Đóng gói đúng thứ tự cột [AI INPUT] -> [AI TARGET / POST-COMPLETION] -> [METADATA]
    if task_type == "pickup":
        work["time_window_start"] = parse_lade_timestamps(
            work.get("time_window_start", pd.Series(pd.NA, index=work.index)), ref_year=ref_year, tz=tz
        )
        work["time_window_end"] = parse_lade_timestamps(
            work.get("time_window_end", pd.Series(pd.NA, index=work.index)), ref_year=ref_year, tz=tz
        )
        work["sla_buffer_minutes"] = (
            (work["time_window_end"] - work["pickup_time"]).dt.total_seconds() / 60.0
        ).round(2)
        work["is_sla_breached"] = (
            work["time_window_end"].notna() & (work["pickup_time"] > work["time_window_end"])
        )
        cols = [
            "city_std", "order_id", "order_date", "region_id", "courier_id", "aoi_id", "aoi_type",
            "lng", "lat", "accept_time", "time_window_start", "time_window_end",
            "accept_gps_lng", "accept_gps_lat", "has_accept_gps", "distance_km",
            "pickup_time", "pickup_gps_lng", "pickup_gps_lat", "has_pickup_gps",
            "duration_minutes", "sla_buffer_minutes", "is_sla_breached", "is_overnight_rollover",
            "batch_id", "source_file",
        ]
    else:
        cols = [
            "city_std", "order_id", "order_date", "region_id", "courier_id", "aoi_id", "aoi_type",
            "lng", "lat", "accept_time",
            "accept_gps_lng", "accept_gps_lat", "has_accept_gps", "distance_km",
            "delivery_time", "delivery_gps_lng", "delivery_gps_lat", "has_delivery_gps",
            "duration_minutes", "is_overnight_rollover",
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
    # Chuẩn hóa bảng mạng lưới đường: thay maxspeed (khuyết 98.7%) bằng tốc độ suy từ cấp đường fclass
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
    # Chuẩn hóa bảng quỹ đạo 20s: chuyển `ds` -> `traj_date` (DATE) và `gps_time` -> TIMESTAMPTZ (+08:00)
    gov = contract.get("execution_governance", {})
    ref_year = int(gov.get("ref_year", 2022))
    tz = str(gov.get("timezone", "Asia/Shanghai"))
    work = df.copy()
    work["postman_id"] = work["postman_id"].astype(str).str.strip()
    work["gps_time"] = parse_lade_timestamps(work["gps_time"], ref_year=ref_year, tz=tz)
    work["traj_date"] = parse_lade_dates(work.get("ds"), work["gps_time"], ref_year=ref_year)
    work["x_local_m"] = pd.to_numeric(work["x_local_m"], errors="coerce")
    work["y_local_m"] = pd.to_numeric(work["y_local_m"], errors="coerce")

    bad = work["gps_time"].isna() | pd.isna(work["traj_date"]) | work["x_local_m"].isna() | work["y_local_m"].isna()
    rejected = work.loc[bad].copy()
    if not rejected.empty:
        rejected["_reject_reason"] = "INVALID_TRAJECTORY_TS_OR_COORD"
    work = work.loc[~bad].copy()
    work["batch_id"] = batch_id
    work["source_file"] = source_file
    cols = ["postman_id", "traj_date", "gps_time", "x_local_m", "y_local_m", "batch_id", "source_file"]
    return work[cols].reset_index(drop=True), rejected


def transform_openstreetmap(df: pd.DataFrame, *, batch_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Chuẩn hóa bảng địa điểm tiện ích OpenStreetMap sang schema source_external.geographic_data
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


def transform_weather(
    df: pd.DataFrame,
    *,
    contract: dict[str, Any] | None = None,
    batch_id: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Chuẩn hóa dữ liệu Open-Meteo về TIMESTAMPTZ (+08:00 Asia/Shanghai), sinh `obs_date` (DATE) + `obs_hour` (0..23)
    tz = str((contract or {}).get("execution_governance", {}).get("timezone", "Asia/Shanghai"))
    work = df.copy()
    parsed_obs = pd.to_datetime(work["obs_time"], errors="coerce")
    work["obs_time"] = parsed_obs.dt.tz_localize(tz) if parsed_obs.dt.tz is None else parsed_obs.dt.tz_convert(tz)
    work["temperature_c"] = pd.to_numeric(work["temperature_c"], errors="coerce")
    work["humidity_pct"] = pd.to_numeric(work.get("humidity_pct"), errors="coerce")
    work["precipitation_mm"] = pd.to_numeric(work["precipitation_mm"], errors="coerce").fillna(0.0)
    work["wind_speed_kmh"] = pd.to_numeric(work.get("wind_speed_kmh"), errors="coerce")

    bad = work["obs_time"].isna() | work["temperature_c"].isna() | work["city_std"].isna()
    rej = work.loc[bad].copy()
    work = work.loc[~bad].copy()
    work["obs_date"] = work["obs_time"].dt.date
    work["obs_hour"] = work["obs_time"].dt.hour.astype(int)
    work["is_rainy"] = work["precipitation_mm"] > 0.2
    work["batch_id"] = batch_id
    work["source_name"] = "weather"
    cols = [
        "city_std", "obs_time", "obs_date", "obs_hour",
        "temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh",
        "is_rainy", "batch_id", "source_name",
    ]
    return work[cols].reset_index(drop=True), rej
