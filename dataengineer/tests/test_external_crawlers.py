from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.crawlers import (
    BBox,
    CrawlError,
    HttpClientHelper,
    HttpResponsePayload,
    NonJsonResponseError,
    OpenMeteoCollector,
    OpenStreetMapCollector,
    RawBatchWriter,
    build_overpass_query,
    compute_sha256_file,
    generate_tiles,
    load_source_config,
)

CONFIGS_DIR = Path(__file__).resolve().parents[1] / "configs"


def _noop_sleep(_seconds: float) -> None:
    return None


def test_source_yaml_configs_valid() -> None:
    osm = load_source_config("openstreetmap", CONFIGS_DIR)
    assert osm["source_name"] == "openstreetmap"
    assert osm["source_type"] == "public_api"
    assert len(osm["endpoints"]) >= 2
    assert set(osm["cities"].keys()) == {"jl", "yt", "sh", "hz", "cq"}

    meteo = load_source_config("open_meteo", CONFIGS_DIR)
    assert meteo["source_name"] == "open_meteo"
    assert meteo["source_type"] == "public_api"
    assert "archive" in meteo["endpoints"] and "forecast" in meteo["endpoints"]
    assert set(meteo["cities"].keys()) == {"jl", "yt", "sh", "hz", "cq"}


def test_osm_grid_tiling_and_query_generation() -> None:
    bbox = BBox(south=37.40, west=121.30, north=37.65, east=121.55)
    tiles = generate_tiles(bbox, tile_deg=0.12)
    # 0.25 / 0.12 = 3 rows, 3 cols -> 9 tiles
    assert len(tiles) == 9
    assert tiles[0][2].south == 37.40
    assert tiles[-1][2].north == 37.65
    assert tiles[-1][2].east == 121.55

    cfg = load_source_config("openstreetmap", CONFIGS_DIR)
    ql = build_overpass_query(
        BBox(37.45, 121.38, 37.55, 121.48),
        cfg["query"]["tag_groups"],
        overpass_timeout_seconds=50,
    )
    assert "[out:json][timeout:50];" in ql
    assert 'node["amenity"](37.450000,121.380000,37.550000,121.480000);' in ql
    assert "out center tags;" in ql


def test_http_retry_and_mirror_fallback() -> None:
    calls: list[str] = []

    def fake_transport(*, method: str, url: str, **kwargs: Any) -> HttpResponsePayload:
        calls.append(url)
        if len(calls) == 1:
            return HttpResponsePayload(url=url, status_code=502, body=b"Bad Gateway", content_type="text/html")
        return HttpResponsePayload(
            url=url,
            status_code=200,
            body=json.dumps({"elements": [{"type": "node", "id": 1}]}).encode("utf-8"),
            content_type="application/json",
        )

    helper = HttpClientHelper(max_retries=3, backoff_seconds=[0, 0, 0], sleep_fn=_noop_sleep, transport_fn=fake_transport)
    data, raw_bytes, used_url = helper.fetch_json(
        ["https://mirror-1.example/api", "https://mirror-2.example/api"],
        method="POST",
        form_data={"data": "[out:json];out;"},
    )
    assert len(calls) == 2
    assert calls[0] == "https://mirror-1.example/api"
    assert calls[1] == "https://mirror-2.example/api"
    assert used_url == "https://mirror-2.example/api"
    assert len(data["elements"]) == 1
    assert raw_bytes.startswith(b"{")


def test_osm_collect_parse_dedup_and_immutability(tmp_path: Path) -> None:
    sample_tile_payload = {
        "version": 0.6,
        "elements": [
            {
                "type": "node",
                "id": 1001,
                "lat": 37.5101,
                "lon": 121.4002,
                "tags": {"amenity": "post_office", "name": "Yantai Post"},
            },
            {
                "type": "way",
                "id": 2002,
                "center": {"lat": 37.5150, "lon": 121.4100},
                "tags": {"building": "apartments"},
            },
            # Duplicate element across overlapping tile boundary
            {
                "type": "node",
                "id": 1001,
                "lat": 37.5101,
                "lon": 121.4002,
                "tags": {"amenity": "post_office", "name": "Yantai Post"},
            },
        ],
    }

    def fake_transport(*, method: str, url: str, **kwargs: Any) -> HttpResponsePayload:
        return HttpResponsePayload(
            url=url,
            status_code=200,
            body=json.dumps(sample_tile_payload).encode("utf-8"),
            content_type="application/json",
        )

    http = HttpClientHelper(max_retries=2, backoff_seconds=[0], sleep_fn=_noop_sleep, transport_fn=fake_transport)
    collector = OpenStreetMapCollector(
        configs_dir=CONFIGS_DIR,
        raw_storage_dir=tmp_path / "raw_storage",
        http_client=http,
        sleep_fn=_noop_sleep,
    )

    out = collector.collect(cities=["yt"], mode="sample")
    batch_dir = Path(out["batch_dir"])
    meta = out["metadata"]
    assert meta["status"] == "stored"
    assert meta["record_count"] == 3
    assert len(meta["files"]) == 1

    # Verify SHA-256 matches actual raw file on disk (AC-04)
    raw_file = batch_dir / meta["files"][0]["path"]
    assert compute_sha256_file(raw_file) == meta["files"][0]["checksum_sha256"]

    # Parse from Raw Storage -> deduplicates (node, 1001)
    records = collector.parse_batch_from_raw(batch_dir)
    assert len(records) == 2
    by_id = {(r["osm_type"], r["osm_id"]): r for r in records}
    assert by_id[("node", 1001)]["place_name"] == "Yantai Post"
    assert by_id[("node", 1001)]["tag_group"] == "amenity"
    assert by_id[("node", 1001)]["category"] == "post_office"
    assert by_id[("way", 2002)]["lat"] == 37.5150
    assert by_id[("way", 2002)]["place_name"] is None
    assert by_id[("way", 2002)]["tag_group"] == "building"
    assert by_id[("way", 2002)]["category"] == "apartments"

    # Immutability check: attempting to overwrite original file without skip raises FileExistsError
    writer = RawBatchWriter(
        raw_storage_dir=tmp_path / "raw_storage",
        source_name="openstreetmap",
        batch_id=meta["batch_id"],
    )
    try:
        writer.write_original("tile_yt_r00_c00.json", b"{}", skip_if_exists=False)
        raise AssertionError("Expected FileExistsError when overwriting immutable raw file")
    except FileExistsError:
        pass


def test_osm_non_json_error_marks_batch_failed(tmp_path: Path) -> None:
    def fake_html_error(*, method: str, url: str, **kwargs: Any) -> HttpResponsePayload:
        return HttpResponsePayload(
            url=url,
            status_code=200,
            body=b"<html><body>Overpass busy</body></html>",
            content_type="text/html",
        )

    http = HttpClientHelper(max_retries=2, backoff_seconds=[0], sleep_fn=_noop_sleep, transport_fn=fake_html_error)
    collector = OpenStreetMapCollector(
        configs_dir=CONFIGS_DIR,
        raw_storage_dir=tmp_path / "raw_storage",
        http_client=http,
        sleep_fn=_noop_sleep,
    )

    try:
        collector.collect(cities=["yt"], mode="sample", endpoints_override=["https://bad.example/api"])
        raise AssertionError("Expected NonJsonResponseError")
    except NonJsonResponseError:
        pass

    batches = RawBatchWriter.list_batches(tmp_path / "raw_storage", source_name="openstreetmap")
    assert len(batches) == 1
    assert batches[0]["status"] == "failed"
    assert (Path(batches[0]["batch_dir"]) / "error_response.txt").exists()


def test_open_meteo_collect_and_parse_hourly_daily(tmp_path: Path) -> None:
    sample_meteo = {
        "latitude": 37.52,
        "longitude": 121.32,
        "hourly": {
            "time": ["2023-07-01T09:00", "2023-07-01T10:00"],
            "temperature_2m": [28.5, 30.9],
            "relative_humidity_2m": [66, 62],
            "precipitation": [0.0, 1.2],
            "rain": [0.0, 1.2],
            "snowfall": [0.0, 0.0],
            "wind_speed_10m": [5.0, 4.1],
            "cloud_cover": [10, 0],
            "weather_code": [1, 61],
        },
        "daily": {
            "time": ["2023-07-01"],
            "temperature_2m_max": [31.2],
            "temperature_2m_min": [21.6],
            "precipitation_sum": [1.2],
            "rain_sum": [1.2],
            "wind_speed_10m_max": [16.8],
            "weather_code": [61],
        },
    }

    def fake_transport(*, method: str, url: str, **kwargs: Any) -> HttpResponsePayload:
        return HttpResponsePayload(
            url=url,
            status_code=200,
            body=json.dumps(sample_meteo).encode("utf-8"),
            content_type="application/json",
        )

    http = HttpClientHelper(max_retries=2, backoff_seconds=[0], sleep_fn=_noop_sleep, transport_fn=fake_transport)
    collector = OpenMeteoCollector(
        configs_dir=CONFIGS_DIR,
        raw_storage_dir=tmp_path / "raw_storage",
        http_client=http,
        sleep_fn=_noop_sleep,
    )

    out = collector.collect(cities=["yt", "jl"], mode="archive", start_date="2023-07-01", end_date="2023-07-01")
    batch_dir = Path(out["batch_dir"])
    assert out["metadata"]["status"] == "stored"
    assert len(out["metadata"]["files"]) == 2

    parsed = collector.parse_batch_from_raw(batch_dir)
    assert len(parsed["hourly"]) == 4  # 2 cities * 2 hours
    assert len(parsed["daily"]) == 2   # 2 cities * 1 day
    first_h = parsed["hourly"][0]
    assert first_h["mmdd"] == "07-01"
    assert first_h["api_mode"] == "archive"
    assert first_h["temperature_2m"] == 28.5
    assert parsed["daily"][0]["precipitation_sum"] == 1.2


def test_duckdb_upsert_idempotency_if_available(tmp_path: Path) -> None:
    try:
        import polars as pl
        from src.warehouse import DuckDBWarehouse
    except ImportError:
        return

    db_path = tmp_path / "wh.duckdb"
    wh = DuckDBWarehouse(db_path)

    pq1 = tmp_path / "batch1.parquet"
    pl.DataFrame(
        {
            "osm_type": ["node", "way"],
            "osm_id": [1, 2],
            "place_name": ["Old Name", "Tower"],
        }
    ).write_parquet(pq1)

    r1 = wh.upsert_parquet(
        parquet_path=pq1,
        layer="bronze",
        table_name="ext_osm_places",
        key_columns=["osm_type", "osm_id"],
        source_file="batch1",
    )
    assert r1["row_count"] == 2

    # Second batch overlaps (node, 1) with updated name + adds new (node, 3)
    pq2 = tmp_path / "batch2.parquet"
    pl.DataFrame(
        {
            "osm_type": ["node", "node"],
            "osm_id": [1, 3],
            "place_name": ["New Name", "Shop"],
        }
    ).write_parquet(pq2)

    r2 = wh.upsert_parquet(
        parquet_path=pq2,
        layer="bronze",
        table_name="ext_osm_places",
        key_columns=["osm_type", "osm_id"],
        source_file="batch2",
    )
    # 2 existing - 1 replaced + 2 inserted = 3 unique rows total (AC-14)
    assert r2["row_count"] == 3
    q = wh.query_sql("SELECT place_name FROM bronze.ext_osm_places WHERE osm_type='node' AND osm_id=1")
    assert q["rows"][0]["place_name"] == "New Name"
