# Mục đích: Thu thập dữ liệu khí tượng lịch sử theo giờ (năm 2022) từ Open-Meteo Archive API cho các đô thị LaDe.

from __future__ import annotations

import os
import time
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.collectors.api_client import ResilientAPIClient
from dataengineer.pipeline_2_external.error_handling import record_collection_error
from dataengineer.pipeline_2_external.parsers import parse_json_bytes
from dataengineer.raw_storage.writer import RawStorageWriter


class WeatherCollector(BaseCollector):
    # Gọi Open-Meteo API lấy nhiệt độ, độ ẩm, lượng mưa, tốc độ gió khớp giai đoạn 05/2022-10/2022 của LaDe

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        super().__init__(source_config, contract)
        self.logger = get_logger("pipeline_2.weather")
        self.writer = RawStorageWriter(contract)
        url_env = str(source_config.get("url_env", "WEATHER_API_BASE_URL"))
        self.endpoint = os.getenv(url_env) or str(source_config["default_url"])
        self.client = ResilientAPIClient(
            timeout_seconds=int(source_config.get("timeout_seconds", 25)),
            max_retries=int(source_config.get("max_retries", 3)),
            retry_backoff_seconds=float(source_config.get("retry_backoff_seconds", 1.5)),
            user_agent=str(source_config.get("user_agent", "LaDe-DE/1.0")),
            api_key_env=source_config.get("api_key_env"),
        )

    @staticmethod
    def extract_hourly_records(payload: dict[str, Any], city_std: str) -> pd.DataFrame:
        # Chuyển mảng chuỗi thời gian theo giờ của Open-Meteo thành bảng dòng và khử trùng (city_std, obs_time)
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        temps = hourly.get("temperature_2m") or [None] * len(times)
        hums = hourly.get("relative_humidity_2m") or [None] * len(times)
        precs = hourly.get("precipitation") or [0.0] * len(times)
        winds = hourly.get("wind_speed_10m") or [None] * len(times)

        rows = [
            {
                "city_std": city_std,
                "obs_time": t,
                "temperature_c": temps[i],
                "humidity_pct": hums[i],
                "precipitation_mm": precs[i],
                "wind_speed_kmh": winds[i],
            }
            for i, t in enumerate(times)
        ]
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.drop_duplicates(subset=["city_std", "obs_time"], keep="last").reset_index(drop=True)
        return df

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        targets = list(self.source_config.get("target_cities", []))
        if sample:
            targets = targets[:2]

        dr = self.source_config.get("date_range", {})
        start_date = dr.get("sample_start_date", "2022-06-01") if sample else dr.get("full_start_date", "2022-05-01")
        end_date = dr.get("sample_end_date", "2022-06-14") if sample else dr.get("full_end_date", "2022-10-31")
        hourly_vars = ",".join(self.source_config.get("hourly_variables", ["temperature_2m", "precipitation"]))
        sleep_sec = float(self.source_config.get("rate_limit_sleep_seconds", 0.5))
        reports_dir = get_storage_path(self.contract, "reports_dir", create=True)
        results: list[RawBatchResult] = []

        for idx, city_cfg in enumerate(targets):
            city_std = str(city_cfg["city_std"])
            batch_id = generate_batch_id("weather", tag=city_std.lower())
            params = {
                "latitude": city_cfg["latitude"],
                "longitude": city_cfg["longitude"],
                "start_date": start_date,
                "end_date": end_date,
                "hourly": hourly_vars,
                "timezone": "Asia/Shanghai",
            }
            try:
                if idx > 0:
                    time.sleep(sleep_sec)

                # Bước 1: Gọi Open-Meteo API và bảo toàn nguyên vẹn file weather_response.json
                raw_bytes = self.client.request_bytes("GET", self.endpoint, params=params)
                payload = parse_json_bytes(raw_bytes)
                if not isinstance(payload, dict):
                    raise ValueError("Phản hồi từ Open-Meteo API không phải JSON object hợp lệ.")

                # Bước 2: Bóc tách bảng giờ (chống trùng giữa các lần cào do Data Warehouse đảm nhiệm)
                df = self.extract_hourly_records(payload, city_std)
                res = self.writer.write_dataframe_batch(
                    batch_id=batch_id,
                    pipeline_id="pipeline_2",
                    source_name="weather",
                    source_type="public_api",
                    dataset_group="weather_data",
                    df=df,
                    raw_bytes=raw_bytes,
                    original_filename="weather_response.json",
                    extra_meta={"city_std": city_std, "start_date": start_date, "end_date": end_date},
                )
                self.logger.info("Đã lưu Raw Batch Open-Meteo %s (%s): %d dòng giờ", res.batch_id, city_std, res.record_count)
                results.append(res)
            except Exception as exc:
                self.logger.error("Thu thập Open-Meteo thất bại tại %s: %s", city_std, exc)
                record_collection_error(
                    reports_dir,
                    source_name="weather",
                    stage="collect",
                    error_message=str(exc),
                    context={"city_std": city_std, "params": params},
                )
                results.append(
                    self.writer.write_failed_batch(
                        batch_id=batch_id,
                        pipeline_id="pipeline_2",
                        source_name="weather",
                        source_type="public_api",
                        dataset_group="weather_data",
                        error_message=str(exc),
                    )
                )

        return results
