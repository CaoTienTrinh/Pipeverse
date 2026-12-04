from __future__ import annotations

import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.security import (
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    HEADER_WORKSPACE_ID,
    sign_internal_request,
)
from app.core.storage import ObjectStorageClient
from app.ingest.csv_to_parquet import convert_csv_to_parquet
from app.main import create_app
from app.profiling.profiler import profile_dataframe


def test_csv_ingest_typing_and_profiling(tmp_path: Path) -> None:
    csv_content = "order_id,order_time,product,amount,rating,is_member,city,note\nORD-001,2026-06-01 08:15:00,Ca phe sua,45000,5,true,Ho Chi Minh,\nORD-002,2026-06-01 09:00:00,Tra dao,55000,4,false,Ha Noi,Khach quen\nORD-003,2026-06-02 10:30:00,Ca phe sua,48000,5,true,Ho Chi Minh,\nORD-004,2026-06-02 11:00:00,Bac xiu,50000,3,false,Da Nang,\nORD-005,2026-06-03 14:20:00,Tra dao,52000,4,true,Ho Chi Minh,\nORD-006,2026-06-04 16:00:00,Ca phe sua,49000,5,true,Ho Chi Minh,\nORD-007,2026-06-05 17:10:00,Matcha,990000,2,false,Ha Noi,Don tiec cong ty\nORD-007,2026-06-05 17:10:00,Matcha,990000,2,false,Ha Noi,Don tiec cong ty"
    csv_file = tmp_path / "sales.csv"
    csv_file.write_text(csv_content, encoding="utf-8")
    parquet_file = tmp_path / "sales.parquet"

    df, parquet_bytes = convert_csv_to_parquet(csv_file, parquet_file)
    assert parquet_bytes > 0
    assert df.shape == (8, 8)

    profile = profile_dataframe(df, size_bytes=csv_file.stat().st_size)
    assert profile.dataset_kind in ("event_log", "timeseries")
    assert profile.rows == 8
    assert profile.cols == 8
    assert profile.time_range is not None
    assert profile.time_range.column == "order_time"

    by_name = {c.name: c for c in profile.columns}
    assert by_name["order_time"].type == "datetime"
    assert by_name["product"].type == "categorical"
    assert by_name["amount"].type == "numeric"
    assert by_name["rating"].type == "ordinal"
    assert by_name["is_member"].type == "boolean"
    assert by_name["city"].type == "geo"

    warning_codes = {w.code for w in profile.warnings}
    assert "high_missing" in warning_codes
    assert "duplicate_rows" in warning_codes
    assert any(p.pack == "retail" for p in profile.suggested_packs)


async def test_internal_preview_query_endpoint(tmp_path: Path) -> None:
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text("id,name,amount\n1,A,10\n2,B,20\n3,C,30\n", encoding="utf-8")

    local_root = tmp_path / "storage"
    parquet_rel = "workspaces/ws_test/parquet/ds1/v1.parquet"
    parquet_abs = local_root / parquet_rel
    convert_csv_to_parquet(csv_file, parquet_abs)

    settings = Settings(storage_driver="local", local_storage_dir=str(local_root))
    app = create_app()
    app.state.storage_client = ObjectStorageClient(settings)

    payload = {
        "workspace_id": "ws_test",
        "parquet_path": parquet_rel,
        "page": 1,
        "limit": 2,
    }
    raw = json.dumps(payload).encode("utf-8")
    secret = get_settings().internal_service_secret.get_secret_value()
    ts, sig = sign_internal_request(secret, "POST", "/internal/query", raw)
    headers = {
        "Content-Type": "application/json",
        HEADER_TIMESTAMP: ts,
        HEADER_SIGNATURE: sig,
        HEADER_WORKSPACE_ID: "ws_test",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/internal/query", content=raw, headers=headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_rows"] == 3
    assert data["columns"] == ["id", "name", "amount"]
    assert len(data["rows"]) == 2
    assert data["rows"][0]["name"] == "A"
