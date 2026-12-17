from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Literal

from src.crawlers.base import (
    CrawlError,
    HttpClientHelper,
    NonJsonResponseError,
    RawBatchWriter,
    load_source_config,
    utc_now_iso,
)

OpenMeteoMode = Literal["archive", "forecast"]


def _extract_mmdd(iso_time_or_date: str) -> str:
    """Extract MM-DD string from 'YYYY-MM-DD' or 'YYYY-MM-DDTHH:MM' without inventing years for LaDe."""
    date_part = iso_time_or_date.split("T")[0]
    parts = date_part.split("-")
    if len(parts) == 3:
        return f"{parts[1]}-{parts[2]}"
    return date_part


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    return float(val)


def _safe_int(val: Any) -> int | None:
    if val is None:
        return None
    return int(val)


class OpenMeteoCollector:
    """
    Pipeline 2 collector for Open-Meteo Public API (Archive & Forecast).
    - Saves raw immutable JSON per city in Raw Storage with SHA-256 checksums.
    - Parses strictly from Raw Storage on disk into hourly and daily tables.
    """

    SOURCE_NAME = "open_meteo"

    def __init__(
        self,
        *,
        configs_dir: str | Path,
        raw_storage_dir: str | Path,
        http_client: HttpClientHelper | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = load_source_config(self.SOURCE_NAME, configs_dir)
        self.raw_storage_dir = Path(raw_storage_dir).resolve()
        http_cfg = self.config.get("http", {})
        self.request_delay_seconds = float(http_cfg.get("request_delay_seconds", 0.5))
        self._sleep = sleep_fn
        self.http = http_client or HttpClientHelper(
            user_agent=str(http_cfg.get("user_agent", "PipeverseDataEngineer/0.1")),
            timeout_seconds=float(http_cfg.get("timeout_seconds", 30)),
            max_retries=int(http_cfg.get("max_retries", 3)),
            backoff_seconds=[float(x) for x in http_cfg.get("backoff_seconds", [2, 5, 10])],
            sleep_fn=sleep_fn,
        )

    def _validate_cities(self, cities: list[str] | None) -> list[str]:
        available = self.config.get("cities", {})
        selected = [c.strip().lower() for c in (cities or list(available.keys()))]
        invalid = [c for c in selected if c not in available]
        if invalid:
            raise ValueError(f"Unknown city code(s) {invalid}. Allowed: {list(available.keys())}")
        return selected

    def collect(
        self,
        *,
        cities: list[str] | None = None,
        mode: OpenMeteoMode = "archive",
        start_date: str | None = None,
        end_date: str | None = None,
        past_days: int | None = None,
        forecast_days: int | None = None,
        resume_batch_id: str | None = None,
        endpoint_override: str | None = None,
    ) -> dict[str, Any]:
        if mode not in ("archive", "forecast"):
            raise ValueError(f"Unsupported Open-Meteo mode: {mode!r}. Allowed: 'archive', 'forecast'")

        selected_cities = self._validate_cities(cities)
        endpoints_cfg = self.config.get("endpoints", {})
        endpoint_url = endpoint_override or str(endpoints_cfg[mode])
        defaults = self.config.get("defaults", {})
        tz = str(defaults.get("timezone", "Asia/Shanghai"))
        vars_cfg = self.config.get("variables", {})
        hourly_vars = list(vars_cfg.get("hourly", []))
        daily_vars = list(vars_cfg.get("daily", []))

        archive_defaults = defaults.get("archive", {})
        forecast_defaults = defaults.get("forecast", {})
        eff_start = start_date or str(archive_defaults.get("start_date", "2023-05-01"))
        eff_end = end_date or str(archive_defaults.get("end_date", "2023-10-31"))
        eff_past = past_days if past_days is not None else int(forecast_defaults.get("past_days", 2))
        eff_forecast = (
            forecast_days if forecast_days is not None else int(forecast_defaults.get("forecast_days", 7))
        )

        writer = RawBatchWriter(
            raw_storage_dir=self.raw_storage_dir,
            source_name=self.SOURCE_NAME,
            source_type=str(self.config.get("source_type", "public_api")),
            batch_id=resume_batch_id or "",
        )

        params_meta: dict[str, Any] = {
            "cities": selected_cities,
            "mode": mode,
            "endpoint": endpoint_url,
            "timezone": tz,
            "hourly_variables": hourly_vars,
            "daily_variables": daily_vars,
        }
        if mode == "archive":
            params_meta["start_date"] = eff_start
            params_meta["end_date"] = eff_end
        else:
            params_meta["past_days"] = eff_past
            params_meta["forecast_days"] = eff_forecast

        writer.write_metadata(status="running", record_count=0, params=params_meta)

        total_hourly_points = 0
        total_daily_points = 0
        cities_fetched = 0
        request_specs: list[dict[str, Any]] = []

        try:
            for city_code in selected_cities:
                city_cfg = self.config["cities"][city_code]
                raw_filename = f"{city_code}_{mode}.json"
                query_params: dict[str, Any] = {
                    "latitude": city_cfg["lat"],
                    "longitude": city_cfg["lng"],
                    "hourly": ",".join(hourly_vars),
                    "daily": ",".join(daily_vars),
                    "timezone": tz,
                }
                if mode == "archive":
                    query_params["start_date"] = eff_start
                    query_params["end_date"] = eff_end
                else:
                    query_params["past_days"] = eff_past
                    query_params["forecast_days"] = eff_forecast

                request_specs.append(
                    {
                        "city_code": city_code,
                        "endpoint": endpoint_url,
                        "params": query_params,
                        "raw_file": f"original/{raw_filename}",
                    }
                )

                if resume_batch_id and writer.has_original(raw_filename):
                    existing = json.loads(
                        (writer.original_dir / raw_filename).read_text(encoding="utf-8")
                    )
                    total_hourly_points += len(existing.get("hourly", {}).get("time", []))
                    total_daily_points += len(existing.get("daily", {}).get("time", []))
                    continue

                if cities_fetched > 0 and self.request_delay_seconds > 0:
                    self._sleep(self.request_delay_seconds)

                parsed_json, raw_bytes, _used_url = self.http.fetch_json(
                    endpoint_url,
                    method="GET",
                    params=query_params,
                )
                if parsed_json.get("error"):
                    raise CrawlError(
                        f"Open-Meteo API returned error for {city_code}: {parsed_json.get('reason')}"
                    )

                writer.write_original(
                    raw_filename,
                    raw_bytes,
                    fmt="json",
                    skip_if_exists=bool(resume_batch_id),
                )
                total_hourly_points += len(parsed_json.get("hourly", {}).get("time", []))
                total_daily_points += len(parsed_json.get("daily", {}).get("time", []))
                cities_fetched += 1

            writer.write_auxiliary(
                "request_spec.json",
                json.dumps(request_specs, ensure_ascii=False, indent=2),
            )
            meta = writer.write_metadata(
                status="stored",
                record_count=total_hourly_points + total_daily_points,
                params=params_meta,
                extra={
                    "hourly_record_count": total_hourly_points,
                    "daily_record_count": total_daily_points,
                    "cities_fetched": cities_fetched,
                },
            )
            return {"batch_dir": str(writer.batch_dir), "metadata": meta}

        except NonJsonResponseError as exc:
            writer.write_auxiliary("error_response.txt", exc.raw_body)
            writer.write_metadata(
                status="failed",
                record_count=total_hourly_points + total_daily_points,
                error_message=str(exc),
                params=params_meta,
            )
            raise
        except Exception as exc:  # noqa: BLE001
            writer.write_metadata(
                status="failed",
                record_count=total_hourly_points + total_daily_points,
                error_message=str(exc),
                params=params_meta,
            )
            if isinstance(exc, CrawlError):
                raise
            raise CrawlError(f"Open-Meteo crawl failed: {exc}") from exc

    def parse_batch_from_raw(self, batch_dir: str | Path) -> dict[str, list[dict[str, Any]]]:
        """
        Parse immutable raw JSON files from disk into canonical hourly and daily record lists.
        Returns {'hourly': [...], 'daily': [...]}.
        """
        bdir = Path(batch_dir).resolve()
        meta_path = bdir / "metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Batch metadata not found: {meta_path}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        batch_id = str(meta["batch_id"])
        ingested_at = str(meta.get("ingestion_time") or utc_now_iso())
        api_mode = str(meta.get("params", {}).get("mode", "archive"))

        original_dir = bdir / "original"
        raw_files = sorted(original_dir.glob("*.json"))
        if not raw_files:
            raise FileNotFoundError(f"No raw JSON files found in {original_dir}")

        hourly_dedup: dict[tuple[str, str], dict[str, Any]] = {}
        daily_dedup: dict[tuple[str, str], dict[str, Any]] = {}

        for rf in raw_files:
            # Filename format: <city_code>_<mode>.json
            parts = rf.stem.split("_")
            city_code = parts[0] if parts else "unknown"
            payload = json.loads(rf.read_text(encoding="utf-8"))
            lat = _safe_float(payload.get("latitude"))
            lng = _safe_float(payload.get("longitude"))

            hourly = payload.get("hourly") or {}
            h_times = hourly.get("time") or []
            for idx, ts in enumerate(h_times):
                ts_str = str(ts)
                key = (city_code, ts_str)
                hourly_dedup[key] = {
                    "city_code": city_code,
                    "observed_at": ts_str,
                    "mmdd": _extract_mmdd(ts_str),
                    "lat": lat,
                    "lng": lng,
                    "temperature_2m": _safe_float((hourly.get("temperature_2m") or [None] * len(h_times))[idx]),
                    "relative_humidity_2m": _safe_float(
                        (hourly.get("relative_humidity_2m") or [None] * len(h_times))[idx]
                    ),
                    "precipitation": _safe_float((hourly.get("precipitation") or [None] * len(h_times))[idx]),
                    "rain": _safe_float((hourly.get("rain") or [None] * len(h_times))[idx]),
                    "snowfall": _safe_float((hourly.get("snowfall") or [None] * len(h_times))[idx]),
                    "wind_speed_10m": _safe_float((hourly.get("wind_speed_10m") or [None] * len(h_times))[idx]),
                    "cloud_cover": _safe_float((hourly.get("cloud_cover") or [None] * len(h_times))[idx]),
                    "weather_code": _safe_int((hourly.get("weather_code") or [None] * len(h_times))[idx]),
                    "api_mode": api_mode,
                    "batch_id": batch_id,
                    "ingested_at": ingested_at,
                }

            daily = payload.get("daily") or {}
            d_times = daily.get("time") or []
            for idx, dt_str_raw in enumerate(d_times):
                dt_str = str(dt_str_raw)
                key = (city_code, dt_str)
                daily_dedup[key] = {
                    "city_code": city_code,
                    "observed_date": dt_str,
                    "mmdd": _extract_mmdd(dt_str),
                    "lat": lat,
                    "lng": lng,
                    "temperature_2m_max": _safe_float(
                        (daily.get("temperature_2m_max") or [None] * len(d_times))[idx]
                    ),
                    "temperature_2m_min": _safe_float(
                        (daily.get("temperature_2m_min") or [None] * len(d_times))[idx]
                    ),
                    "precipitation_sum": _safe_float(
                        (daily.get("precipitation_sum") or [None] * len(d_times))[idx]
                    ),
                    "rain_sum": _safe_float((daily.get("rain_sum") or [None] * len(d_times))[idx]),
                    "wind_speed_10m_max": _safe_float(
                        (daily.get("wind_speed_10m_max") or [None] * len(d_times))[idx]
                    ),
                    "weather_code": _safe_int((daily.get("weather_code") or [None] * len(d_times))[idx]),
                    "api_mode": api_mode,
                    "batch_id": batch_id,
                    "ingested_at": ingested_at,
                }

        return {
            "hourly": list(hourly_dedup.values()),
            "daily": list(daily_dedup.values()),
        }
