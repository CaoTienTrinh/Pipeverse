# Mục đích: Task 5 — Biến đổi dữ liệu đã làm sạch sang đúng cấu trúc schema đích của từng nguồn (AC-06).

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from .convert import epsg3857_to_wgs84, haversine_km, parse_wkt_linestring_3857, wgs84_to_epsg3857
from .identifiers import make_deterministic_id
from .mapping import map_city_and_columns
from .standardize import (
    transform_delivery_or_pickup,
    transform_openstreetmap,
    transform_road_network,
    transform_trajectory,
    transform_weather,
)


@dataclass
class TransformationOutcome:
    # Kết quả sau biến đổi: bảng khớp schema đích và các dòng chuyển đổi thất bại (nếu có)
    transformed_df: pd.DataFrame
    rejected_df: pd.DataFrame


def transform_dataset(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    contract: dict[str, Any],
    batch_id: str,
    source_file: str,
) -> TransformationOutcome:
    if df.empty:
        return TransformationOutcome(transformed_df=df.copy(), rejected_df=pd.DataFrame())

    # Bước 1: Ánh xạ tên cột nguồn và chuẩn hóa tên thành phố về city_std
    mapped = map_city_and_columns(df, dataset_type=dataset_type, contract=contract, source_file=source_file)

    # Bước 2: Biến đổi kiểu dữ liệu, thời gian và tọa độ theo đặc thù riêng của từng nguồn
    if dataset_type in ("delivery", "pickup"):
        valid, rej = transform_delivery_or_pickup(
            mapped, task_type=dataset_type, contract=contract, batch_id=batch_id, source_file=source_file
        )
    elif dataset_type == "road_network":
        valid, rej = transform_road_network(mapped, contract=contract, batch_id=batch_id, source_file=source_file)
    elif dataset_type == "trajectory":
        valid, rej = transform_trajectory(mapped, contract=contract, batch_id=batch_id, source_file=source_file)
    elif dataset_type in ("openstreetmap", "geographic_data"):
        valid, rej = transform_openstreetmap(mapped, batch_id=batch_id)
    elif dataset_type in ("weather", "weather_data"):
        valid, rej = transform_weather(mapped, contract=contract, batch_id=batch_id)
    else:
        raise ValueError(f"Chưa hỗ trợ loại dữ liệu transformation: {dataset_type}")

    return TransformationOutcome(transformed_df=valid, rejected_df=rej)


__all__ = [
    "TransformationOutcome",
    "epsg3857_to_wgs84",
    "haversine_km",
    "make_deterministic_id",
    "parse_wkt_linestring_3857",
    "transform_dataset",
    "wgs84_to_epsg3857",
]
