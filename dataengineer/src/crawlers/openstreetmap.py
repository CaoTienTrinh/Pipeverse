from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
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

CrawlMode = Literal["sample", "full"]


@dataclass(frozen=True)
class BBox:
    south: float
    west: float
    north: float
    east: float

    def __post_init__(self) -> None:
        if self.south >= self.north:
            raise ValueError(f"Invalid BBox: south ({self.south}) must be < north ({self.north})")
        if self.west >= self.east:
            raise ValueError(f"Invalid BBox: west ({self.west}) must be < east ({self.east})")

    def as_overpass_str(self) -> str:
        return f"{self.south:.6f},{self.west:.6f},{self.north:.6f},{self.east:.6f}"


def generate_tiles(bbox: BBox, tile_deg: float) -> list[tuple[int, int, BBox]]:
    """Split a bounding box into deterministic (row_idx, col_idx, tile_bbox) grid cells."""
    if tile_deg <= 0:
        raise ValueError(f"tile_deg must be > 0, got {tile_deg}")

    lat_span = bbox.north - bbox.south
    lng_span = bbox.east - bbox.west
    n_rows = max(1, math.ceil(lat_span / tile_deg))
    n_cols = max(1, math.ceil(lng_span / tile_deg))

    tiles: list[tuple[int, int, BBox]] = []
    for r in range(n_rows):
        s = bbox.south + r * tile_deg
        n = min(bbox.north, s + tile_deg)
        if s >= n:
            continue
        for c in range(n_cols):
            w = bbox.west + c * tile_deg
            e = min(bbox.east, w + tile_deg)
            if w >= e:
                continue
            tiles.append((r, c, BBox(south=s, west=w, north=n, east=e)))
    return tiles


def build_overpass_query(
    bbox: BBox,
    tag_groups: list[dict[str, Any]],
    *,
    overpass_timeout_seconds: int = 50,
) -> str:
    """Build deterministic Overpass QL query returning JSON with center coordinates for ways."""
    bbox_str = bbox.as_overpass_str()
    clauses: list[str] = []
    for group in tag_groups:
        flt = str(group["filter"]).strip()
        for el_type in group.get("element_types", ["node"]):
            clauses.append(f"  {el_type}{flt}({bbox_str});")
    joined = "\n".join(clauses)
    return f"[out:json][timeout:{int(overpass_timeout_seconds)}];\n(\n{joined}\n);\nout center tags;\n"


def _classify_osm_tags(
    tags: dict[str, Any],
    priority_keys: list[str],
) -> tuple[str | None, str | None]:
    for key in priority_keys:
        val = tags.get(key)
        if val is not None and str(val).strip():
            return key, str(val).strip()
    return None, None


class OpenStreetMapCollector:
    """
    Pipeline 2 collector for OpenStreetMap Overpass API.
    - Stores raw immutable JSON per tile in Raw Storage.
    - Supports sample mode (1 small bbox per city) and full mode (grid tiling + resume).
    - Parses strictly from Raw Storage files on disk and deduplicates tile overlaps by (osm_type, osm_id).
    """

    SOURCE_NAME = "openstreetmap"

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
        self.request_delay_seconds = float(http_cfg.get("request_delay_seconds", 1.5))
        self._sleep = sleep_fn
        self.http = http_client or HttpClientHelper(
            user_agent=str(http_cfg.get("user_agent", "PipeverseDataEngineer/0.1")),
            timeout_seconds=float(http_cfg.get("timeout_seconds", 60)),
            max_retries=int(http_cfg.get("max_retries", 3)),
            backoff_seconds=[float(x) for x in http_cfg.get("backoff_seconds", [2, 5, 10])],
            sleep_fn=sleep_fn,
        )

    def _validate_cities(self, cities: list[str] | None) -> list[str]:
        available = self.config.get("cities", {})
        selected = [c.strip().lower() for c in (cities or ["yt"])]
        invalid = [c for c in selected if c not in available]
        if invalid:
            raise ValueError(f"Unknown city code(s) {invalid}. Allowed: {list(available.keys())}")
        return selected

    def collect(
        self,
        *,
        cities: list[str] | None = None,
        mode: CrawlMode = "sample",
        tile_deg: float | None = None,
        resume_batch_id: str | None = None,
        endpoints_override: list[str] | None = None,
    ) -> dict[str, Any]:
        selected_cities = self._validate_cities(cities)
        query_cfg = self.config.get("query", {})
        tag_groups = list(query_cfg.get("tag_groups", []))
        overpass_timeout = int(query_cfg.get("overpass_timeout_seconds", 50))
        effective_tile_deg = float(tile_deg or query_cfg.get("default_tile_deg", 0.12))
        endpoints = list(endpoints_override or self.config.get("endpoints", []))

        writer = RawBatchWriter(
            raw_storage_dir=self.raw_storage_dir,
            source_name=self.SOURCE_NAME,
            source_type=str(self.config.get("source_type", "public_api")),
            batch_id=resume_batch_id or "",
        )

        params_meta = {
            "cities": selected_cities,
            "mode": mode,
            "tile_deg": effective_tile_deg,
            "endpoints": endpoints,
        }
        writer.write_metadata(status="running", record_count=0, params=params_meta)

        total_raw_elements = 0
        tiles_fetched = 0
        tiles_skipped = 0
        request_specs: list[dict[str, Any]] = []

        try:
            for city_code in selected_cities:
                city_cfg = self.config["cities"][city_code]
                bbox_vals = city_cfg["sample_bbox"] if mode == "sample" else city_cfg["full_bbox"]
                bbox = BBox(*[float(v) for v in bbox_vals])
                tiles = (
                    [(0, 0, bbox)]
                    if mode == "sample"
                    else generate_tiles(bbox, effective_tile_deg)
                )

                for r_idx, c_idx, tile_bbox in tiles:
                    tile_filename = f"tile_{city_code}_r{r_idx:02d}_c{c_idx:02d}.json"
                    query_ql = build_overpass_query(
                        tile_bbox,
                        tag_groups,
                        overpass_timeout_seconds=overpass_timeout,
                    )
                    request_specs.append(
                        {
                            "city_code": city_code,
                            "tile_file": f"original/{tile_filename}",
                            "bbox": [tile_bbox.south, tile_bbox.west, tile_bbox.north, tile_bbox.east],
                            "query": query_ql,
                        }
                    )

                    if resume_batch_id and writer.has_original(tile_filename):
                        existing_json = json.loads(
                            (writer.original_dir / tile_filename).read_text(encoding="utf-8")
                        )
                        total_raw_elements += len(existing_json.get("elements", []))
                        tiles_skipped += 1
                        continue

                    if tiles_fetched > 0 and self.request_delay_seconds > 0:
                        self._sleep(self.request_delay_seconds)

                    parsed_json, raw_bytes, _used_url = self.http.fetch_json(
                        endpoints,
                        method="POST",
                        form_data={"data": query_ql},
                    )
                    writer.write_original(
                        tile_filename,
                        raw_bytes,
                        fmt="json",
                        skip_if_exists=bool(resume_batch_id),
                    )
                    total_raw_elements += len(parsed_json.get("elements", []))
                    tiles_fetched += 1

            writer.write_auxiliary(
                "request_spec.json",
                json.dumps(request_specs, ensure_ascii=False, indent=2),
            )
            if request_specs:
                writer.write_auxiliary("request.overpassql", request_specs[0]["query"])

            meta = writer.write_metadata(
                status="stored",
                record_count=total_raw_elements,
                params=params_meta,
                extra={
                    "tiles_fetched": tiles_fetched,
                    "tiles_skipped_resume": tiles_skipped,
                },
            )
            return {"batch_dir": str(writer.batch_dir), "metadata": meta}

        except NonJsonResponseError as exc:
            writer.write_auxiliary("error_response.txt", exc.raw_body)
            writer.write_metadata(
                status="failed",
                record_count=total_raw_elements,
                error_message=str(exc),
                params=params_meta,
                extra={"tiles_fetched": tiles_fetched, "tiles_skipped_resume": tiles_skipped},
            )
            raise
        except Exception as exc:  # noqa: BLE001
            writer.write_metadata(
                status="failed",
                record_count=total_raw_elements,
                error_message=str(exc),
                params=params_meta,
                extra={"tiles_fetched": tiles_fetched, "tiles_skipped_resume": tiles_skipped},
            )
            if isinstance(exc, CrawlError):
                raise
            raise CrawlError(f"OpenStreetMap crawl failed: {exc}") from exc

    def parse_batch_from_raw(self, batch_dir: str | Path) -> list[dict[str, Any]]:
        """
        Parse immutable raw JSON tiles from disk into flat canonical records.
        Deduplicates overlapping tile boundaries using primary key (osm_type, osm_id).
        """
        bdir = Path(batch_dir).resolve()
        meta_path = bdir / "metadata.json"
        if not meta_path.exists():
            raise FileNotFoundError(f"Batch metadata not found: {meta_path}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        batch_id = str(meta["batch_id"])
        ingested_at = str(meta.get("ingestion_time") or utc_now_iso())

        tag_groups = self.config.get("query", {}).get("tag_groups", [])
        priority_keys = [str(g["key"]) for g in tag_groups] or ["amenity", "shop", "highway", "building"]

        original_dir = bdir / "original"
        tile_files = sorted(original_dir.glob("tile_*.json"))
        if not tile_files:
            raise FileNotFoundError(f"No raw tile JSON files found in {original_dir}")

        deduped: dict[tuple[str, int], dict[str, Any]] = {}

        for tf in tile_files:
            # Filename format: tile_<city_code>_r00_c00.json
            parts = tf.stem.split("_")
            city_code = parts[1] if len(parts) >= 2 else "unknown"
            payload = json.loads(tf.read_text(encoding="utf-8"))
            elements = payload.get("elements", [])

            for el in elements:
                osm_type = str(el.get("type", "")).strip().lower()
                raw_id = el.get("id")
                if not osm_type or raw_id is None:
                    continue
                osm_id = int(raw_id)

                lat = el.get("lat")
                lng = el.get("lon")
                if (lat is None or lng is None) and isinstance(el.get("center"), dict):
                    lat = el["center"].get("lat")
                    lng = el["center"].get("lon")
                if lat is None or lng is None:
                    continue

                tags = el.get("tags") if isinstance(el.get("tags"), dict) else {}
                tag_group, category = _classify_osm_tags(tags, priority_keys)
                place_name_raw = tags.get("name") or tags.get("name:en") or tags.get("name:zh")
                place_name = str(place_name_raw).strip() if place_name_raw is not None else None
                if place_name == "":
                    place_name = None

                key = (osm_type, osm_id)
                if key in deduped:
                    continue

                deduped[key] = {
                    "osm_type": osm_type,
                    "osm_id": osm_id,
                    "city_code": city_code,
                    "lat": float(lat),
                    "lng": float(lng),
                    "place_name": place_name,
                    "tag_group": tag_group,
                    "category": category,
                    "tags_json": json.dumps(tags, ensure_ascii=False, sort_keys=True),
                    "batch_id": batch_id,
                    "ingested_at": ingested_at,
                }

        return list(deduped.values())
