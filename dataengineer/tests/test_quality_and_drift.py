from __future__ import annotations

from pathlib import Path

import duckdb
from fastapi.testclient import TestClient
from prefect.testing.utilities import prefect_test_harness

from src.api.main import app
from src.quality import detect_schema_drift, evaluate_table_contract


def test_schema_drift_breaking_and_non_breaking() -> None:
    prev_schema = {
        "file_metadata": {"canonical_file_type": "csv"},
        "columns": [
            {"name": "order_id", "normalized_dtype": "int64", "logical_type": "id_int", "nullable": False},
            {"name": "lng", "normalized_dtype": "float64", "logical_type": "geo_wgs84_lng", "nullable": False},
            {"name": "city", "normalized_dtype": "string", "logical_type": "categorical", "nullable": False},
        ],
    }

    # Non-breaking: new column + logical type shift
    curr_non_breaking = {
        "file_metadata": {"canonical_file_type": "csv"},
        "columns": [
            {"name": "order_id", "normalized_dtype": "int64", "logical_type": "id_int", "nullable": False},
            {"name": "lng", "normalized_dtype": "float64", "logical_type": "geo_projected", "nullable": False},
            {"name": "city", "normalized_dtype": "string", "logical_type": "categorical", "nullable": False},
            {"name": "extra_note", "normalized_dtype": "string", "logical_type": "text", "nullable": True},
        ],
    }
    rep1 = detect_schema_drift(
        table_name="delivery_test",
        previous_schema=prev_schema,
        current_schema=curr_non_breaking,
    )
    assert rep1.has_drift is True
    assert rep1.has_breaking_drift is False
    assert rep1.non_breaking_count == 2

    # Breaking: column removed + type changed + file type changed
    curr_breaking = {
        "file_metadata": {"canonical_file_type": "tsv"},
        "columns": [
            {"name": "order_id", "normalized_dtype": "string", "logical_type": "text", "nullable": True},
            {"name": "lng", "normalized_dtype": "float64", "logical_type": "geo_wgs84_lng", "nullable": False},
        ],
    }
    rep2 = detect_schema_drift(
        table_name="delivery_test",
        previous_schema=prev_schema,
        current_schema=curr_breaking,
    )
    assert rep2.has_drift is True
    assert rep2.has_breaking_drift is True
    kinds = {c.kind for c in rep2.changes}
    assert {"file_type_changed", "column_removed", "type_changed", "nullability_widened"} <= kinds


def test_quality_contract_quarantine_and_api(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "quality_test.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    from src.config import get_settings

    get_settings.cache_clear()

    # Seed bronze.delivery_sh with 10 valid rows + 2 bad rows (invalid city & out-of-bounds lng)
    con = duckdb.connect(str(db_file))
    con.execute("CREATE SCHEMA bronze")
    con.execute(
        """
        CREATE TABLE bronze.delivery_sh (
            order_id BIGINT, city VARCHAR, courier_id BIGINT,
            lng DOUBLE, lat DOUBLE, accept_time VARCHAR, delivery_time VARCHAR, ds BIGINT
        )
        """
    )
    valid_rows = [
        (i, "Shanghai", 10 + i, 121.47, 31.23, "06-04 08:10:00", "06-04 10:15:00", 604)
        for i in range(1, 11)
    ]
    bad_rows = [
        (99, "UnknownCity", 99, 121.47, 31.23, "bad-time", "06-04 10:15:00", 604),
        (100, "Shanghai", 100, 999.0, 31.23, "06-04 08:10:00", "06-04 10:15:00", 604),
    ]
    con.executemany(
        "INSERT INTO bronze.delivery_sh VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        valid_rows + bad_rows,
    )
    con.close()

    report = evaluate_table_contract(db_file, table_name="delivery_sh", schema_name="bronze")
    assert report.status == "FAIL"
    assert report.quarantined_rows >= 2

    client = TestClient(app)
    c_resp = client.get("/api/v1/quality/contracts")
    assert c_resp.status_code == 200
    assert c_resp.json()["count"] == 3

    runs_resp = client.get("/api/v1/quality/runs?table_name=delivery_sh")
    assert runs_resp.status_code == 200
    assert runs_resp.json()["count"] == 1

    q_resp = client.get("/api/v1/quality/quarantine/delivery_sh")
    assert q_resp.status_code == 200
    q_data = q_resp.json()
    assert q_data["quarantined_count"] >= 2
    failed_rules = {row["_failed_rule"] for row in q_data["rows"]}
    assert "valid_lade_city" in failed_rules
    assert "lng_wgs84_china_bounds" in failed_rules

    get_settings.cache_clear()


def test_webhook_consecutive_uploads_detect_breaking_drift(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "drift_webhook.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_file))
    from src.config import get_settings

    get_settings.cache_clear()
    client = TestClient(app)

    csv_v1 = b"order_id,city,amount\n1,Shanghai,10.5\n2,Jilin,20.0\n"
    csv_v2 = b"order_id,amount\n1,10.5\n2,20.0\n"  # 'city' column dropped!

    with prefect_test_harness():
        r1 = client.post(
            "/webhooks/sync/upload",
            headers={"X-Webhook-Secret": "dev-webhook-secret"},
            files={"file": ("partner_feed.csv", csv_v1, "text/csv")},
            data={"dataset_group": "external", "upload_minio": "false", "sync_duckdb": "true", "run_async": "false"},
        )
        assert r1.status_code == 202, r1.text
        assert r1.json()["result"]["items"][0]["duckdb"]["schema_drift"]["has_drift"] is False

        r2 = client.post(
            "/webhooks/sync/upload",
            headers={"X-Webhook-Secret": "dev-webhook-secret"},
            files={"file": ("partner_feed.csv", csv_v2, "text/csv")},
            data={"dataset_group": "external", "upload_minio": "false", "sync_duckdb": "true", "run_async": "false"},
        )
        assert r2.status_code == 202, r2.text
        drift2 = r2.json()["result"]["items"][0]["duckdb"]["schema_drift"]
        assert drift2["has_breaking_drift"] is True

    drift_api = client.get("/api/v1/quality/drift?table_name=partner_feed&breaking_only=true")
    assert drift_api.status_code == 200
    assert drift_api.json()["count"] == 1
    assert drift_api.json()["events"][0]["changes"][0]["kind"] == "column_removed"
    get_settings.cache_clear()
