# Mục đích: Kiểm tra quy tắc nghiệp vụ (thời lượng giao nhận hợp lệ 0..7 ngày, tọa độ nằm trong hộp bao từng đô thị).

from __future__ import annotations

from typing import Any

import pandas as pd


def check_business_rules(
    df: pd.DataFrame,
    dataset_type: str,
    rules_cfg: dict[str, Any],
    contract: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    bad_mask = pd.Series(False, index=df.index)
    reason_col = pd.Series("", index=df.index, dtype="object")
    rules = rules_cfg.get("rules") or {}

    if dataset_type in ("delivery", "pickup"):
        # Quy tắc 1: Thời điểm hoàn tất không sớm hơn lúc nhận đơn và không treo quá 7 ngày
        dur_cfg = rules.get("positive_duration", {})
        min_m = float(dur_cfg.get("min_minutes", 0.0))
        max_m = float(dur_cfg.get("max_minutes", 10080.0))
        bad_dur = (df["duration_minutes"] < min_m) | (df["duration_minutes"] > max_m)
        reason_col = reason_col.where(~bad_dur, "DURATION_OUT_OF_BOUNDS")
        bad_mask = bad_mask | bad_dur

        # Quy tắc 2: Tọa độ điểm dừng phải nằm trong khung địa lý của đúng thành phố đó
        city_reg = contract.get("city_registry") or {}
        coarse = contract.get("crs_governance", {}).get("china_coarse_bounds", {})
        bad_coord = (
            (df["lng"] < float(coarse.get("lng_min", 70.0)))
            | (df["lng"] > float(coarse.get("lng_max", 140.0)))
            | (df["lat"] < float(coarse.get("lat_min", 15.0)))
            | (df["lat"] > float(coarse.get("lat_max", 55.0)))
        )
        for city_name, info in city_reg.items():
            bbox = info.get("bbox")
            if not bbox:
                continue
            in_city = df["city_std"] == city_name
            if in_city.any():
                out_box = in_city & (
                    (df["lng"] < float(bbox["lng_min"]))
                    | (df["lng"] > float(bbox["lng_max"]))
                    | (df["lat"] < float(bbox["lat_min"]))
                    | (df["lat"] > float(bbox["lat_max"]))
                )
                bad_coord = bad_coord | out_box

        reason_col = reason_col.where(~bad_coord, "OUTSIDE_CITY_BOUNDING_BOX")
        bad_mask = bad_mask | bad_coord

    elif dataset_type == "road_network":
        bad_len = (df["length_m"] <= 0.0) | (df["assumed_speed_kmh"] <= 0.0)
        reason_col = reason_col.where(~bad_len, "NON_POSITIVE_ROAD_LENGTH_OR_SPEED")
        bad_mask = bad_mask | bad_len

    elif dataset_type == "trajectory":
        min_c = float(rules.get("trajectory_bounds_and_speed", {}).get("min_local_coord", 1000.0))
        bad_tr = (df["x_local_m"] <= min_c) | (df["y_local_m"] <= min_c)
        reason_col = reason_col.where(~bad_tr, "TRAJECTORY_COORD_NOISE")
        bad_mask = bad_mask | bad_tr

    elif dataset_type in ("openstreetmap", "geographic_data"):
        c_cfg = rules.get("coordinate_bounds", {})
        bad_osm = (
            (df["lng"] < float(c_cfg.get("lng_min", 70.0)))
            | (df["lng"] > float(c_cfg.get("lng_max", 140.0)))
            | (df["lat"] < float(c_cfg.get("lat_min", 15.0)))
            | (df["lat"] > float(c_cfg.get("lat_max", 55.0)))
        )
        reason_col = reason_col.where(~bad_osm, "OSM_COORD_OUT_OF_BOUNDS")
        bad_mask = bad_mask | bad_osm

    elif dataset_type in ("weather", "weather_data"):
        w_cfg = rules.get("plausible_ranges", {})
        bad_w = (
            (df["temperature_c"] < float(w_cfg.get("temperature_min_c", -50.0)))
            | (df["temperature_c"] > float(w_cfg.get("temperature_max_c", 55.0)))
            | (df["precipitation_mm"] < float(w_cfg.get("precipitation_min_mm", 0.0)))
            | (df["precipitation_mm"] > float(w_cfg.get("precipitation_max_mm", 500.0)))
        )
        reason_col = reason_col.where(~bad_w, "WEATHER_OUT_OF_PLAUSIBLE_RANGE")
        bad_mask = bad_mask | bad_w

    if not bad_mask.any():
        return df, pd.DataFrame()

    bad = df.loc[bad_mask].copy()
    bad["_rule_violated"] = reason_col.loc[bad_mask].replace("", "BUSINESS_RULES")
    return df.loc[~bad_mask].copy(), bad
