"""Post-Warehouse Data Selection (Pipeline 1 Only, Pipeline 2 Only, Combined, and Point-in-Time ML Features)."""

from __future__ import annotations

import json
from typing import Any

from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger
from dataengineer.warehouse.connection import WarehouseConnection


class DataSelector:
    """Exports curated datasets to `data/selected/` across all 3 selection modes + 3 ML feature marts."""

    def __init__(self, connection: WarehouseConnection, contract: dict[str, Any]) -> None:
        self.conn = connection
        self.contract = contract
        self.selected_dir = get_storage_path(contract, "selected_dir", create=True)
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)
        self.logger = get_logger("selection.queries")

    def export_pipeline1_lade_and_ml_features(self) -> dict[str, Any]:
        """Mode 1 (AC-11): LaDe-only datasets + Notion E.2 ML tables (`feat_eta_task`, `feat_route_day`, `feat_region_series`)."""
        # 1. feat_eta_task with strict Point-in-Time (< ds) historical features (Zero Data Leakage!)
        eta_sql = """
        WITH unified AS (
            SELECT
                'delivery' AS task_type, city_std, order_id, courier_id, region_id, aoi_id, aoi_type,
                ds, accept_ts, finish_ts, distance_km, gps_status, is_overnight_rollover, duration_minutes
            FROM source_lade.delivery_data
            WHERE NOT is_overnight_rollover
            UNION ALL
            SELECT
                'pickup' AS task_type, city_std, order_id, courier_id, region_id, aoi_id, aoi_type,
                ds, accept_ts, finish_ts, distance_km, gps_status, is_overnight_rollover, duration_minutes
            FROM source_lade.pickup_data
            WHERE NOT is_overnight_rollover
        ),
        shift_load AS (
            SELECT city_std, courier_id, ds, COUNT(*) AS shift_total_workload
            FROM unified
            GROUP BY city_std, courier_id, ds
        ),
        daily_aoi_stats AS (
            SELECT city_std, task_type, aoi_id, ds,
                   AVG(duration_minutes) AS day_aoi_avg_eta,
                   COUNT(*) AS day_aoi_n
            FROM unified
            GROUP BY city_std, task_type, aoi_id, ds
        ),
        pit_aoi AS (
            SELECT
                city_std,
                task_type,
                aoi_id,
                ds,
                SUM(day_aoi_avg_eta * day_aoi_n) OVER (
                    PARTITION BY city_std, task_type, aoi_id
                    ORDER BY ds
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ) / NULLIF(
                    SUM(day_aoi_n) OVER (
                        PARTITION BY city_std, task_type, aoi_id
                        ORDER BY ds
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    ), 0
                ) AS hist_pit_aoi_eta_min
            FROM daily_aoi_stats
        )
        SELECT
            u.task_type,
            u.city_std,
            u.order_id,
            u.courier_id,
            u.region_id,
            u.aoi_id,
            u.aoi_type,
            u.ds,
            EXTRACT(HOUR FROM u.accept_ts) + EXTRACT(MINUTE FROM u.accept_ts) / 60.0 AS accept_hour_decimal,
            u.distance_km,
            u.gps_status,
            COALESCE(sl.shift_total_workload, 1) AS shift_total_workload,
            p.hist_pit_aoi_eta_min,
            u.duration_minutes AS target_eta_minutes
        FROM unified u
        LEFT JOIN shift_load sl
            ON u.city_std = sl.city_std AND u.courier_id = sl.courier_id AND u.ds = sl.ds
        LEFT JOIN pit_aoi p
            ON u.city_std = p.city_std AND u.task_type = p.task_type AND u.aoi_id = p.aoi_id AND u.ds = p.ds
        """
        df_eta = self.conn.query_df(eta_sql)
        eta_path = self.selected_dir / "feat_eta_task.parquet"
        df_eta.to_parquet(eta_path, index=False)

        # 2. feat_route_day (Ordered stop sequence per courier shift)
        route_sql = """
        WITH unified AS (
            SELECT 'delivery' AS task_type, city_std, courier_id, ds, order_id, aoi_id, lng, lat, accept_ts, finish_ts
            FROM source_lade.delivery_data
            UNION ALL
            SELECT 'pickup' AS task_type, city_std, courier_id, ds, order_id, aoi_id, lng, lat, accept_ts, finish_ts
            FROM source_lade.pickup_data
        )
        SELECT
            city_std,
            courier_id,
            ds,
            ROW_NUMBER() OVER (PARTITION BY city_std, courier_id, ds ORDER BY finish_ts, order_id) AS stop_seq,
            task_type,
            order_id,
            aoi_id,
            lng,
            lat,
            accept_ts,
            finish_ts
        FROM unified
        """
        df_route = self.conn.query_df(route_sql)
        route_path = self.selected_dir / "feat_route_day.parquet"
        df_route.to_parquet(route_path, index=False)

        # 3. feat_region_series (Spatio-temporal demand series)
        df_series = self.conn.query_df("SELECT * FROM gold_analytics.agg_region_hourly ORDER BY city_std, region_id, ds, hour_of_day")
        series_path = self.selected_dir / "feat_region_series.parquet"
        df_series.to_parquet(series_path, index=False)

        return {
            "feat_eta_task": {"path": eta_path.as_posix(), "rows": len(df_eta)},
            "feat_route_day": {"path": route_path.as_posix(), "rows": len(df_route)},
            "feat_region_series": {"path": series_path.as_posix(), "rows": len(df_series)},
        }

    def export_pipeline2_external_only(self) -> dict[str, Any]:
        """Mode 2 (AC-11): External-only datasets (OpenStreetMap & Weather)."""
        df_osm = self.conn.query_df("SELECT * FROM source_external.geographic_data")
        osm_path = self.selected_dir / "external_openstreetmap.parquet"
        df_osm.to_parquet(osm_path, index=False)

        df_weather = self.conn.query_df("SELECT * FROM source_external.weather_data")
        weather_path = self.selected_dir / "external_weather.parquet"
        df_weather.to_parquet(weather_path, index=False)

        return {
            "external_openstreetmap": {"path": osm_path.as_posix(), "rows": len(df_osm)},
            "external_weather": {"path": weather_path.as_posix(), "rows": len(df_weather)},
        }

    def export_combined_multisource(self) -> dict[str, Any]:
        """Mode 3 (AC-12): Cross-pipeline joined views with explicit link criteria & match-rate audit."""
        df_osm_comb = self.conn.query_df("SELECT * FROM gold_analytics.lade_osm_combined")
        osm_comb_path = self.selected_dir / "combined_lade_osm.parquet"
        df_osm_comb.to_parquet(osm_comb_path, index=False)
        osm_matched = int((df_osm_comb["nearby_osm_amenities_1km"] > 0).sum()) if not df_osm_comb.empty else 0
        osm_rate = round(osm_matched / len(df_osm_comb), 4) if len(df_osm_comb) > 0 else 0.0

        df_w_comb = self.conn.query_df("SELECT * FROM gold_analytics.lade_weather_combined")
        w_comb_path = self.selected_dir / "combined_lade_weather.parquet"
        df_w_comb.to_parquet(w_comb_path, index=False)
        w_matched = int(df_w_comb["temperature_c"].notna().sum()) if not df_w_comb.empty else 0
        w_rate = round(w_matched / len(df_w_comb), 4) if len(df_w_comb) > 0 else 0.0

        summary = {
            "lade_plus_openstreetmap": {
                "join_criteria": "Same city_std AND WGS84 Haversine distance <= 1.0 km around AOI centroid",
                "total_aoi_rows": len(df_osm_comb),
                "aois_with_nearby_osm_poi": osm_matched,
                "match_rate": osm_rate,
                "output_path": osm_comb_path.as_posix(),
            },
            "lade_plus_weather": {
                "join_criteria": "Joined on (city_std, ds, hour_of_day) under documented ref_year=2022",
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
            "Exported combined datasets: LaDe+OSM (%d rows, match=%.1f%%), LaDe+Weather (%d rows, match=%.1f%%)",
            len(df_osm_comb),
            osm_rate * 100,
            len(df_w_comb),
            w_rate * 100,
        )
        return summary

    def export_all_modes(self) -> dict[str, Any]:
        return {
            "mode_1_pipeline1_lade_and_ml": self.export_pipeline1_lade_and_ml_features(),
            "mode_2_pipeline2_external": self.export_pipeline2_external_only(),
            "mode_3_combined_multisource": self.export_combined_multisource(),
        }
