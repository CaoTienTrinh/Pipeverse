"""OpenStreetMap Overpass API Collector for LaDe cities (AC-02, AC-04, AC-08)."""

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


class OpenStreetMapCollector(BaseCollector):
    """Collects urban amenities and shops in LaDe city bounding boxes via Overpass API."""

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        super().__init__(source_config, contract)
        self.logger = get_logger("pipeline_2.osm")
        self.writer = RawStorageWriter(contract)
        url_env = str(source_config.get("url_env", "OSM_OVERPASS_URL"))
        env_url = os.getenv(url_env)
        primary = env_url or str(source_config["default_url"])
        fallbacks = [] if env_url else [str(u) for u in source_config.get("fallback_urls", [])]
        self.endpoints = [primary] + [u for u in fallbacks if u != primary]
        self.endpoint = primary
        self.client = ResilientAPIClient(
            timeout_seconds=int(source_config.get("timeout_seconds", 30)),
            max_retries=int(source_config.get("max_retries", 3)),
            retry_backoff_seconds=float(source_config.get("retry_backoff_seconds", 2.0)),
            user_agent=str(source_config.get("user_agent", "LaDe-DE/1.0")),
        )

    @staticmethod
    def extract_elements(payload: dict[str, Any], city_std: str) -> pd.DataFrame:
        rows: list[dict[str, Any]] = []
        for elem in payload.get("elements", []):
            lat = elem.get("lat") or elem.get("center", {}).get("lat")
            lon = elem.get("lon") or elem.get("center", {}).get("lon")
            tags = elem.get("tags") or {}
            if "amenity" in tags:
                cat = "amenity"
                subcat = str(tags.get("amenity"))
            elif "shop" in tags:
                cat = "shop"
                subcat = str(tags.get("shop"))
            else:
                cat = "poi"
                subcat = None

            rows.append(
                {
                    "osm_type": str(elem.get("type", "node")),
                    "osm_id": elem.get("id"),
                    "city_std": city_std,
                    "latitude": lat,
                    "longitude": lon,
                    "place_name": tags.get("name") or tags.get("name:en"),
                    "category": cat,
                    "subcategory": subcat,
                }
            )
        return pd.DataFrame(rows)

    def _fetch_from_mirrors(self, query: str) -> bytes:
        last_exc: Exception | None = None
        for ep in self.endpoints:
            try:
                return self.client.request_bytes("POST", ep, data={"data": query})
            except Exception as exc:
                last_exc = exc
                self.logger.warning("Overpass mirror %s unavailable, trying next if any: %s", ep, exc)
        assert last_exc is not None
        raise last_exc

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        targets = list(self.source_config.get("target_cities", []))
        if sample:
            targets = targets[:2]  # Jilin + Yantai in quick sample mode

        template = str(self.source_config["query_template"])
        sleep_sec = float(self.source_config.get("rate_limit_sleep_seconds", 1.0))
        reports_dir = get_storage_path(self.contract, "reports_dir", create=True)
        results: list[RawBatchResult] = []

        for idx, city_cfg in enumerate(targets):
            city_std = str(city_cfg["city_std"])
            south, west, north, east = city_cfg["bbox"]
            query = template.format(south=south, west=west, north=north, east=east)
            batch_id = generate_batch_id("openstreetmap", tag=city_std.lower())

            try:
                if idx > 0:
                    time.sleep(sleep_sec)
                raw_bytes = self._fetch_from_mirrors(query)
                payload = parse_json_bytes(raw_bytes)
                if not isinstance(payload, dict):
                    raise ValueError("Expected JSON object from Overpass API")
                df = self.extract_elements(payload, city_std)
                res = self.writer.write_dataframe_batch(
                    batch_id=batch_id,
                    pipeline_id="pipeline_2",
                    source_name="openstreetmap",
                    source_type="public_api",
                    dataset_group="geographic_data",
                    df=df,
                    raw_bytes=raw_bytes,
                    original_filename="response.json",
                    extra_files={"request.overpassql": query},
                    extra_meta={"city_std": city_std, "bbox": city_cfg["bbox"]},
                )
                self.logger.info("Stored OSM raw batch %s (%s): %d POIs", res.batch_id, city_std, res.record_count)
                results.append(res)
            except Exception as exc:
                self.logger.error("OSM collection failed for %s: %s", city_std, exc)
                record_collection_error(
                    reports_dir,
                    source_name="openstreetmap",
                    stage="collect",
                    error_message=str(exc),
                    context={"city_std": city_std, "endpoint": self.endpoint},
                )
                results.append(
                    self.writer.write_failed_batch(
                        batch_id=batch_id,
                        pipeline_id="pipeline_2",
                        source_name="openstreetmap",
                        source_type="public_api",
                        dataset_group="geographic_data",
                        error_message=str(exc),
                    )
                )

        return results
