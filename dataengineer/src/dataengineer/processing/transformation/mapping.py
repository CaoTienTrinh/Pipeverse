# Mục đích: Chuẩn hóa địa danh thành phố về `city_std` (K5) và ánh xạ tên trường tọa độ nguồn về tên chuẩn.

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

    # Bước 1: Chuẩn hóa cột thành phố (tiếng Anh, tiếng Trung hoặc mã file) về 5 giá trị city_std thống nhất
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

    # Bước 2: Giữ nguyên tên cột thời gian rõ nghĩa nghiệp vụ (accept_time, delivery_time, pickup_time, gps_time);
    # chỉ ánh xạ tên cột tọa độ đặc thù của OSM và Trajectory
    if dataset_type in ("openstreetmap", "geographic_data"):
        out = out.rename(columns={"latitude": "lat", "longitude": "lng"})
    elif dataset_type == "trajectory":
        # Giữ nguyên postman_id (K2: không đổi sang courier_id vì 2 nhánh không cùng hệ định danh)
        out = out.rename(columns={"lng": "x_local_m", "lat": "y_local_m"})

    return out
