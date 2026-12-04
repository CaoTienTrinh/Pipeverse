from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pytest

from app.ingest.api_connector import validate_public_http_url
from app.ingest.multi_reader import ingest_file_to_parquet
from app.profiling.profiler import profile_dataframe
from app.typing.detector import detect_column_semantics, detect_dataset_kind


def test_tier1_tsv_json_jsonl_and_parquet_ingest(tmp_path: Path) -> None:
    # 1. TSV
    tsv_file = tmp_path / "orders.tsv"
    tsv_file.write_text("order_id\trevenue_vnd\tdiscount_pct\nA1\t120000\t10\nA2\t150000\t5\n", encoding="utf-8")
    df_tsv, _, meta_tsv = ingest_file_to_parquet(tsv_file, "orders.tsv", tmp_path / "t1.parquet")
    assert df_tsv.shape == (2, 3)
    assert meta_tsv["source_format"] == "tsv"

    # 2. Nested JSON with records_path + nested object flattening
    json_file = tmp_path / "api_dump.json"
    json_file.write_text(
        json.dumps(
            {
                "meta": {"page": 1},
                "data": {
                    "orders": [
                        {"id": "O1", "amount": "50,000", "customer": {"id": "C1", "city": "HCM"}},
                        {"id": "O2", "amount": "75,000", "customer": {"id": "C2", "city": "HN"}},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    df_json, _, _ = ingest_file_to_parquet(
        json_file,
        "api_dump.json",
        tmp_path / "t2.parquet",
        records_path="data.orders",
    )
    assert df_json.shape == (2, 4)
    assert "customer_city" in df_json.columns
    assert df_json["amount"].dtype.is_numeric()

    # 3. JSONL + Parquet roundtrip
    jsonl_file = tmp_path / "events.jsonl"
    jsonl_file.write_text(
        '{"ts":"2026-06-01","val":1.5}\n{"ts":"2026-06-02","val":2.5}\n',
        encoding="utf-8",
    )
    pq_out = tmp_path / "t3.parquet"
    df_jsonl, _, _ = ingest_file_to_parquet(jsonl_file, "events.jsonl", pq_out)
    assert df_jsonl.shape == (2, 2)

    df_pq, _, meta_pq = ingest_file_to_parquet(pq_out, "t3.parquet", tmp_path / "t4.parquet")
    assert df_pq.shape == (2, 2)
    assert meta_pq["source_format"] == "parquet"


def test_ssrf_guard_blocks_loopback_and_private_urls() -> None:
    with pytest.raises(ValueError, match="Internal hostname"):
        validate_public_http_url("http://localhost:8000/internal/health")
    with pytest.raises(ValueError, match="blocked by SSRF"):
        validate_public_http_url("http://127.0.0.1:9000/pipeverse-data")
    with pytest.raises(ValueError, match="blocked by SSRF"):
        validate_public_http_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(ValueError, match="Only http://"):
        validate_public_http_url("file:///etc/passwd")


def test_tier2_subtypes_and_tier3_six_dataset_kinds() -> None:
    # Check rich subtypes
    df_biz = pl.DataFrame(
        {
            "order_id": [f"ORD-{i:03d}" for i in range(10)],
            "order_date": [f"2026-06-{(i % 5) + 1:02d}" for i in range(10)],
            "revenue_usd": [120.5 + i * 10 for i in range(10)],
            "margin_pct": [12.5, 15.0, 14.0, 18.0, 11.0, 13.0, 16.0, 19.0, 10.0, 17.0],
            "duration_min": [5, 10, 8, 12, 7, 9, 11, 6, 14, 15],
            "lat": [10.76 + i * 0.01 for i in range(10)],
            "lon": [106.66 + i * 0.01 for i in range(10)],
            "satisfaction_likert": [1, 2, 3, 4, 5, 4, 3, 5, 2, 4],
        }
    )
    prof = profile_dataframe(df_biz)
    by_col = {c.name: c for c in prof.columns}

    assert (by_col["order_id"].type, by_col["order_id"].sub_type) == ("id", "identifier")
    assert (by_col["order_date"].type, by_col["order_date"].sub_type) == ("datetime", "date")
    assert (by_col["revenue_usd"].type, by_col["revenue_usd"].sub_type, by_col["revenue_usd"].unit) == (
        "numeric",
        "currency",
        "USD",
    )
    assert (by_col["margin_pct"].type, by_col["margin_pct"].sub_type) == ("numeric", "percentage")
    assert (by_col["duration_min"].type, by_col["duration_min"].sub_type) == ("numeric", "duration")
    assert (by_col["lat"].type, by_col["lat"].sub_type) == ("geo", "coordinate")
    assert (by_col["satisfaction_likert"].type, by_col["satisfaction_likert"].sub_type) == (
        "ordinal",
        "likert",
    )
    assert prof.dataset_kind == "geo"  # lat + lon pair

    # Survey kind
    assert (
        detect_dataset_kind(
            {"q1": "ordinal", "q2": "ordinal", "q3": "ordinal", "gender": "categorical"}
        )
        == "survey"
    )
    # Pure time series kind
    assert detect_dataset_kind({"ts": "datetime", "close_price": "numeric"}) == "timeseries"
    # Event log kind
    assert (
        detect_dataset_kind(
            {"event_id": "id", "ts": "datetime", "action": "categorical", "amount": "numeric"}
        )
        == "event_log"
    )
    # Text corpus kind
    assert detect_dataset_kind({"doc_id": "id", "review_body": "text"}) == "text"
    # Tabular kind
    assert detect_dataset_kind({"age": "numeric", "department": "categorical"}) == "tabular"
    _, sub, _ = detect_column_semantics(pl.Series("priority", ["low", "medium", "high"]))
    assert sub == "level"
