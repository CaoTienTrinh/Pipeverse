# Mục đích: Task 8 — Trích xuất tự do dữ liệu từ Data Warehouse ra `data/selected/` theo 3 chế độ độc lập & kết hợp (AC-11, AC-12).

from __future__ import annotations

import json
from typing import Any

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger
from dataengineer.warehouse.connection import WarehouseConnection


class DataSelector:
    # Xuất các gói dữ liệu Parquet sạch từ Data Warehouse cho 3 kịch bản sử dụng: LaDe thuần, External thuần và Kết hợp đa nguồn

    def __init__(self, connection: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = connection
        self.contract = contract
        self.selected_dir = get_storage_path(contract, "selected_dir", create=True)
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)
        self.logger = get_logger("selection.queries")

    def export_case1_pipeline1_lade_only(self) -> dict[str, Any]:
        # Trường hợp 1 (AC-11): Chỉ lấy dữ liệu từ Pipeline 1 (LaDe Delivery, Pickup, Road Network, Courier Trajectory)
        exports: dict[str, Any] = {}
        mapping = {
            "lade_delivery_selected.parquet": "SELECT * FROM source_lade.delivery_data",
            "lade_pickup_selected.parquet": "SELECT * FROM source_lade.pickup_data",
            "lade_road_network_selected.parquet": "SELECT * FROM source_lade.road_network",
            "lade_courier_trajectory_selected.parquet": "SELECT * FROM source_lade.courier_trajectory",
        }
        for fname, sql in mapping.items():
            df = self.conn.query_df(sql)
            out_path = self.selected_dir / fname
            df.to_parquet(out_path, index=False, compression="snappy")
            exports[fname] = {"path": out_path.as_posix(), "rows": len(df)}
        return exports

    def export_case2_pipeline2_external_only(self) -> dict[str, Any]:
        # Trường hợp 2 (AC-11): Chỉ lấy dữ liệu từ Pipeline 2 (OpenStreetMap POIs & Thời tiết Open-Meteo)
        exports: dict[str, Any] = {}
        mapping = {
            "external_openstreetmap_selected.parquet": "SELECT * FROM source_external.geographic_data",
            "external_weather_selected.parquet": "SELECT * FROM source_external.weather_data",
        }
        for fname, sql in mapping.items():
            df = self.conn.query_df(sql)
            out_path = self.selected_dir / fname
            df.to_parquet(out_path, index=False, compression="snappy")
            exports[fname] = {"path": out_path.as_posix(), "rows": len(df)}
        return exports

    def export_case3_combined_multisource(self) -> dict[str, Any]:
        # Trường hợp 3 (AC-12): Kết hợp dữ liệu giữa Pipeline 1 và Pipeline 2 theo tiêu chí không gian & thời gian rõ ràng
        df_osm_comb = self.conn.query_df("SELECT * FROM source_lade.lade_osm_combined")
        osm_comb_path = self.selected_dir / "combined_lade_osm.parquet"
        df_osm_comb.to_parquet(osm_comb_path, index=False, compression="snappy")
        osm_matched = int((df_osm_comb["nearby_osm_amenities_1km"] > 0).sum()) if not df_osm_comb.empty else 0
        osm_rate = round(osm_matched / len(df_osm_comb), 4) if len(df_osm_comb) > 0 else 0.0

        df_w_comb = self.conn.query_df("SELECT * FROM source_lade.lade_weather_combined")
        w_comb_path = self.selected_dir / "combined_lade_weather.parquet"
        df_w_comb.to_parquet(w_comb_path, index=False, compression="snappy")
        w_matched = int(df_w_comb["temperature_c"].notna().sum()) if not df_w_comb.empty else 0
        w_rate = round(w_matched / len(df_w_comb), 4) if len(df_w_comb) > 0 else 0.0

        summary = {
            "lade_plus_openstreetmap": {
                "join_criteria": "Cùng thành phố (city_std) VÀ khoảng cách Haversine WGS84 <= 1.0 km quanh tâm AOI",
                "total_aoi_rows": len(df_osm_comb),
                "aois_with_nearby_osm_poi": osm_matched,
                "match_rate": osm_rate,
                "output_path": osm_comb_path.as_posix(),
            },
            "lade_plus_weather": {
                "join_criteria": "Liên kết trực tiếp theo (city_std, order_date = obs_date, obs_hour) chuẩn kiểu DATE năm 2022",
                "total_hourly_region_rows": len(df_w_comb),
                "rows_with_weather_matched": w_matched,
                "match_rate": w_rate,
                "output_path": w_comb_path.as_posix(),
            },
        }
        (self.reports_dir / "multisource_combination_report.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self.logger.info(
            "Đã xuất bộ dữ liệu kết hợp: LaDe+OSM (%d dòng, khớp=%.1f%%), LaDe+Weather (%d dòng, khớp=%.1f%%)",
            len(df_osm_comb),
            osm_rate * 100,
            len(df_w_comb),
            w_rate * 100,
        )
        return summary

    def export_all_modes(self) -> dict[str, Any]:
        # Chạy đầy đủ cả 3 chế độ lựa chọn dữ liệu
        return {
            "case_1_pipeline1_lade_only": self.export_case1_pipeline1_lade_only(),
            "case_2_pipeline2_external_only": self.export_case2_pipeline2_external_only(),
            "case_3_combined_multisource": self.export_case3_combined_multisource(),
        }
