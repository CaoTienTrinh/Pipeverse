from __future__ import annotations

import gzip
import io
import lzma
import pickle
import zipfile
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from prefect.testing.utilities import prefect_test_harness

from src.api.main import app
from src.extractors import (
    decompress_to_directory,
    detect_canonical_file_type,
    detect_compression,
    extract_schema_for_file,
    normalize_and_write_parquet,
)
from src.warehouse import DuckDBWarehouse


def test_real_lade_roads_csv_detected_as_tsv_and_wkt(tmp_path: Path) -> None:
    roads_path = Path("LaDe/road-network/roads.csv")
    if not roads_path.exists():
        pytest.skip("LaDe dataset not present")

    assert detect_compression(roads_path) == "none"
    file_type, delim = detect_canonical_file_type(roads_path)
    assert file_type == "tsv"
    assert delim == "\t"

    schema = extract_schema_for_file(roads_path, original_name="roads.csv", sample_rows=100)
    assert schema.file_metadata.canonical_file_type == "tsv"
    assert schema.file_metadata.normalized_filename == "roads.tsv"
    col_map = {c.name: c for c in schema.columns}
    assert col_map["geometry"].logical_type == "wkt_geometry"
    assert col_map["osm_id"].normalized_dtype == "int64"

    out_pq = tmp_path / "roads.parquet"
    stats = normalize_and_write_parquet(
        roads_path,
        canonical_file_type="tsv",
        schema=schema,
        target_parquet_path=out_pq,
        limit_rows=200,
    )
    assert stats["rows"] == 200
    assert stats["cols"] == 12


def test_real_lade_delivery_wgs84_and_mmdd_schema() -> None:
    delivery_path = Path("LaDe/delivery/delivery_jl.csv")
    if not delivery_path.exists():
        pytest.skip("LaDe dataset not present")

    schema = extract_schema_for_file(
        delivery_path, original_name="delivery_jl.csv", sample_rows=100
    )
    assert schema.file_metadata.canonical_file_type == "csv"
    col_map = {c.name: c for c in schema.columns}
    assert col_map["lng"].logical_type == "geo_wgs84_lng"
    assert col_map["lat"].logical_type == "geo_wgs84_lat"
    assert col_map["accept_time"].logical_type == "timestamp_mmdd"
    assert col_map["ds"].logical_type == "date_mmdd"


def test_compressed_gzip_xz_zip_and_pickle_df_lossless(tmp_path: Path) -> None:
    sample_csv = (
        "order_id,city,lng,lat,ds\n"
        "101,Jilin,126.565,43.841,0925\n"
        "102,Jilin,126.566,43.842,0925\n"
        "102,Jilin,126.566,43.842,0925\n"
    ).encode("utf-8")

    # 1. GZIP
    gz_file = tmp_path / "orders_sample.csv.gz"
    with gzip.open(gz_file, "wb") as fh:
        fh.write(sample_csv)
    items_gz = decompress_to_directory(gz_file, tmp_path / "out_gz")
    assert len(items_gz) == 1
    assert items_gz[0].compression == "gzip"
    schema_gz = extract_schema_for_file(
        items_gz[0].path, original_name=items_gz[0].original_name, compression="gzip"
    )
    pq_gz = tmp_path / "orders_gz.parquet"
    stats_gz = normalize_and_write_parquet(
        items_gz[0].path,
        canonical_file_type=schema_gz.file_metadata.canonical_file_type,
        schema=schema_gz,
        target_parquet_path=pq_gz,
    )
    # Lossless: duplicate row is intentionally preserved (3 rows!)
    assert stats_gz["rows"] == 3

    # 2. Pickle + XZ (.pkl.xz)
    pdf = pd.DataFrame(
        {
            "postman_id": ["01890dd2fdc077b8deb7d8c120bf9c9f", "106f5ac22cfd1574b196d16fed62f90d"],
            "lat": [3953700.0, 3953701.2],
            "lng": [3053400.0, 3053398.5],
            "ds": [321, 321],
        }
    )
    pkl_xz = tmp_path / "traj_sample.pkl.xz"
    with lzma.open(pkl_xz, "wb") as fh:
        pickle.dump(pdf, fh)
    items_xz = decompress_to_directory(pkl_xz, tmp_path / "out_xz")
    assert items_xz[0].compression == "xz"
    schema_pkl = extract_schema_for_file(
        items_xz[0].path, original_name=pkl_xz.name, compression="xz"
    )
    assert schema_pkl.file_metadata.canonical_file_type == "pickle_df"
    col_map = {c.name: c for c in schema_pkl.columns}
    assert col_map["postman_id"].logical_type == "id_hash_md5"
    assert col_map["lat"].logical_type == "geo_projected"

    pq_pkl = tmp_path / "traj.parquet"
    stats_pkl = normalize_and_write_parquet(
        items_xz[0].path,
        canonical_file_type="pickle_df",
        schema=schema_pkl,
        target_parquet_path=pq_pkl,
    )
    assert stats_pkl["rows"] == 2
    assert stats_pkl["cols"] == 4


def test_zip_slip_blocked(tmp_path: Path) -> None:
    bad_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../../escape.csv", "a,b\n1,2\n")

    with pytest.raises(ValueError, match="Zip-Slip"):
        decompress_to_directory(bad_zip, tmp_path / "unpacked")


def test_duckdb_schema_registry_and_webhook_upload_zip(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_wh.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    from src.config import get_settings

    get_settings.cache_clear()

    # Create an in-memory ZIP containing a CSV
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "external_orders.csv",
            "order_id,city,amount\n1,Shanghai,120.5\n2,Hangzhou,88.0\n",
        )
    buf.seek(0)

    client = TestClient(app)
    with prefect_test_harness():
        resp = client.post(
            "/webhooks/sync/upload",
            headers={"X-Webhook-Secret": "dev-webhook-secret"},
            files={"file": ("batch_upload.zip", buf.getvalue(), "application/zip")},
            data={
                "dataset_group": "external/test",
                "upload_minio": "false",
                "sync_duckdb": "true",
                "run_async": "false",
            },
        )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["accepted"] is True
    assert body["result"]["files_processed"] == 1
    item = body["result"]["items"][0]
    assert item["compression"] == "zip"
    assert item["canonical_file_type"] == "csv"
    assert item["parquet_stats"]["rows"] == 2

    # Query extracted schema via GET /schemas/external_orders
    sc_resp = client.get("/schemas/external_orders")
    assert sc_resp.status_code == 200
    sc_data = sc_resp.json()
    assert sc_data["canonical_file_type"] == "csv"
    assert sc_data["compression"] == "zip"
    assert sc_data["row_count"] == 2

    # Verify real table in DuckDB
    wh = DuckDBWarehouse(db_file)
    q = wh.query_sql("SELECT COUNT(*) AS cnt FROM bronze.external_orders")
    assert q["rows"][0]["cnt"] == 2
    get_settings.cache_clear()
