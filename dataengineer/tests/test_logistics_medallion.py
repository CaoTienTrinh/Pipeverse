from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.extractors import extract_schema_for_file, normalize_and_write_parquet
from src.transforms import build_gold_logistics_marts, build_silver_logistics_tables
from src.warehouse import DuckDBWarehouse


def test_medallion_bronze_silver_gold_and_all_8_logistics_apis(
    tmp_path: Path, monkeypatch
) -> None:
    sample_files = [
        ("delivery/delivery_jl.csv", "delivery_jl"),
        ("delivery/delivery_sh.csv", "delivery_sh"),
        ("pickup/pickup_jl.csv", "pickup_jl"),
        ("pickup/pickup_sh.csv", "pickup_sh"),
    ]
    for rel, _ in sample_files:
        if not (Path("LaDe") / rel).exists():
            pytest.skip(f"Missing LaDe file: {rel}")

    db_file = tmp_path / "medallion_test.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    from src.config import get_settings

    get_settings.cache_clear()

    wh = DuckDBWarehouse(db_file)
    wh.init_warehouse()

    # Phase 1: Bronze load (20,000 rows for Shanghai to cover real GPS outlier, 5,000 for others)
    for rel, tbl in sample_files:
        src = Path("LaDe") / rel
        schema = extract_schema_for_file(src, original_name=src.name, sample_rows=500)
        pq_path = tmp_path / f"{tbl}.parquet"
        row_cap = 20000 if tbl == "delivery_sh" else 5000
        normalize_and_write_parquet(
            src,
            canonical_file_type=schema.file_metadata.canonical_file_type,
            schema=schema,
            target_parquet_path=pq_path,
            limit_rows=row_cap,
        )
        wh.load_parquet(
            parquet_path=pq_path,
            layer="bronze",
            table_name=tbl,
            source_file=rel,
            minio_object_key=f"bronze/lade/{tbl}.parquet",
        )

    # Phase 2: Silver
    silver_report = build_silver_logistics_tables(db_file)
    assert silver_report["silver_delivery_rows"] == 25000
    assert silver_report["silver_pickup_rows"] == 10000
    assert silver_report["silver_unified_rows"] == 35000
    assert silver_report["invalid_coord_flagged"] >= 1
    assert "IN_WINDOW" in silver_report["pickup_sla_breakdown"]
    assert "EARLY" in silver_report["pickup_sla_breakdown"]

    # Phase 3: Gold
    gold_report = build_gold_logistics_marts(db_file)
    assert gold_report["marts_built"] == 8
    for mart, cnt in gold_report["mart_row_counts"].items():
        assert cnt > 0, f"Gold mart {mart} should not be empty"

    # Phase 4: All 8 FastAPI Endpoints (BE-13..BE-20)
    client = TestClient(app)

    r13 = client.get("/api/v1/logistics/time-trend")
    assert r13.status_code == 200
    assert r13.json()["use_case"] == "BE-13"
    assert len(r13.json()["hourly"]) > 0

    r14 = client.get("/api/v1/logistics/regions")
    assert r14.status_code == 200
    assert r14.json()["use_case"] == "BE-14"
    assert len(r14.json()["by_city"]) == 2

    r15 = client.get("/api/v1/logistics/couriers?limit=10")
    assert r15.status_code == 200
    assert r15.json()["use_case"] == "BE-15"
    assert r15.json()["summary"]["total_couriers"] > 0

    r16 = client.get("/api/v1/logistics/delivery-duration")
    assert r16.status_code == 200
    assert r16.json()["use_case"] == "BE-16"
    assert len(r16.json()["by_city"]) == 2

    r17 = client.get("/api/v1/logistics/pickup-duration")
    assert r17.status_code == 200
    assert r17.json()["use_case"] == "BE-17"
    assert len(r17.json()["distribution_buckets"]) > 0

    r18 = client.get("/api/v1/logistics/pickup-sla")
    assert r18.status_code == 200
    assert r18.json()["use_case"] == "BE-18"
    assert r18.json()["overall"]["total_pickups"] == 10000

    r19 = client.get("/api/v1/logistics/spatial-density?city=Shanghai")
    assert r19.status_code == 200
    assert r19.json()["use_case"] == "BE-19"
    assert r19.json()["cell_count"] > 0
    # Verify Shanghai out-of-bounds glitch (lng ~102) was excluded from spatial density!
    for cell in r19.json()["cells"]:
        assert 120.8 <= cell["lng"] <= 122.2
        assert 30.6 <= cell["lat"] <= 31.9

    r20 = client.get("/api/v1/logistics/compare-modes")
    assert r20.status_code == 200
    assert r20.json()["use_case"] == "BE-20"
    assert len(r20.json()["overall"]) == 2

    get_settings.cache_clear()
