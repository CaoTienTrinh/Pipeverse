"""Column mapping and canonical city standardization (K5)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from dataengineer.common.config_loader import build_city_alias_map, resolve_city_std


def map_city_and_columns(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    contract: dict[str, Any],
    source_file: str,
) -> pd.DataFrame:
    out = df.copy()
    alias_map = build_city_alias_map(contract)
    fallback_city = resolve_city_std(None, contract, fallback_filename=source_file)

    if "city_std" not in out.columns:
        if "city" in out.columns:
            out["city_std"] = (
                out["city"]
                .astype("string")
                .str.strip()
                .str.lower()
                .map(alias_map)
                .fillna(fallback_city if fallback_city else pd.NA)
            )
        elif fallback_city:
            out["city_std"] = fallback_city

    if dataset_type == "delivery":
        rename_map = {
            "accept_time": "accept_time_raw",
            "delivery_time": "finish_time_raw",
            "delivery_gps_lng": "finish_gps_lng",
            "delivery_gps_lat": "finish_gps_lat",
        }
        out = out.rename(columns={k: v for k, v in rename_map.items() if k in out.columns})
    elif dataset_type == "pickup":
        rename_map = {
            "accept_time": "accept_time_raw",
            "pickup_time": "finish_time_raw",
            "pickup_gps_lng": "finish_gps_lng",
            "pickup_gps_lat": "finish_gps_lat",
            "time_window_start": "time_window_start_raw",
            "time_window_end": "time_window_end_raw",
        }
        out = out.rename(columns={k: v for k, v in rename_map.items() if k in out.columns})
    elif dataset_type in ("openstreetmap", "geographic_data"):
        out = out.rename(columns={"latitude": "lat", "longitude": "lng"})
    elif dataset_type == "trajectory":
        out = out.rename(columns={"gps_time": "gps_time_raw", "lng": "x_local_m", "lat": "y_local_m"})

    return out
