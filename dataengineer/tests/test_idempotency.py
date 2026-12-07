"""Acceptance tests for Warehouse Idempotency (AC-14), Failure Isolation (AC-09), Extensibility (AC-13), Raw Checksum (AC-04) & Multi-format (AC-03)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.config_loader import load_contract
from dataengineer.common.metadata import verify_raw_checksum
from dataengineer.pipeline_2_external.parsers import (
    parse_csv_bytes,
    parse_html_table_or_links,
    parse_json_bytes,
    parse_parquet_bytes,
)
from dataengineer.processing.runner import MultiSourcePipelineRunner
from dataengineer.processing.transformation import transform_dataset
from dataengineer.raw_storage.writer import RawStorageWriter
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.loader import WarehouseLoader


class _FailingExternalCollector(BaseCollector):
    """Intentionally raises an exception to verify AC-09 Failure Isolation."""

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        raise RuntimeError("Simulated external API outage")


class _CustomPlugInCollector(BaseCollector):
    """Demonstrates AC-13 Extensibility without touching existing collector modules."""

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        writer = RawStorageWriter(self.contract)
        df = pd.DataFrame(
            [
                {
                    "osm_type": "node",
                    "osm_id": 888001,
                    "city_std": "Jilin",
                    "latitude": 43.838,
                    "longitude": 126.551,
                    "place_name": "PlugIn Hub",
                    "category": "amenity",
                    "subcategory": "post_office",
                }
            ]
        )
        return [
            writer.write_dataframe_batch(
                batch_id=generate_batch_id("custom_plugin"),
                pipeline_id="pipeline_2",
                source_name="openstreetmap",
                source_type="plugin_api",
                dataset_group="geographic_data",
                df=df,
                original_filename="plugin.json",
            )
        ]


def test_warehouse_upsert_idempotency_1000_then_800_overlap_200_new(tmp_path: Path) -> None:
    """Exact verification of docs/dataengineer-docs.md §12 Idempotency scenario (AC-14)."""
    contract = load_contract()
    conn = WarehouseConnection(
        contract,
        engine_mode="duckdb",
        duckdb_path_override=tmp_path / "idempotency_test.duckdb",
    )
    loader = WarehouseLoader(conn, contract)
    loader.initialize_schema()

    def _make_orders(start_id: int, end_id: int) -> pd.DataFrame:
        rows = [
            {
                "order_id": str(i),
                "region_id": "1",
                "city": "Jilin",
                "courier_id": "501",
                "lng": "126.551",
                "lat": "43.838",
                "aoi_id": "101",
                "aoi_type": "1",
                "accept_time": "06-01 08:00:00",
                "accept_gps_lng": "126.549",
                "accept_gps_lat": "43.837",
                "delivery_time": "06-01 09:30:00",
                "delivery_gps_lng": "126.551",
                "delivery_gps_lat": "43.838",
                "ds": "0601",
            }
            for i in range(start_id, end_id + 1)
        ]
        return transform_dataset(
            pd.DataFrame(rows),
            dataset_type="delivery",
            contract=contract,
            batch_id=f"b_{start_id}_{end_id}",
            source_file="delivery_jl.csv",
        ).transformed_df

    try:
        # 1st load: 1,000 records (1..1000)
        batch1 = _make_orders(1, 1000)
        rep1 = loader.load_validated_batch(
            batch1,
            batch_id="batch_1",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep1["rows_inserted"] == 1000
        assert rep1["table_total_after"] == 1000

        # 2nd load: 800 overlapping (201..1000) + 200 new (1001..1200) -> total MUST be 1,200!
        batch2 = _make_orders(201, 1200)
        rep2 = loader.load_validated_batch(
            batch2,
            batch_id="batch_2",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep2["rows_inserted"] == 200
        assert rep2["rows_updated"] == 800
        assert rep2["table_total_after"] == 1200
        assert rep2["reconciled"] is True

        # 3rd load: exact re-run of batch2 -> total MUST remain 1,200!
        rep3 = loader.load_validated_batch(
            batch2,
            batch_id="batch_2_rerun",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep3["rows_inserted"] == 0
        assert rep3["table_total_after"] == 1200
    finally:
        conn.close()


def test_raw_storage_immutability_and_multiformat_parsers(tmp_path: Path) -> None:
    """Verifies AC-03 (CSV, JSON, Parquet, HTML) and AC-04 (Raw SHA-256 preservation)."""
    contract = load_contract()
    contract["storage_paths"]["raw_storage_dir"] = (tmp_path / "raw_storage").as_posix()
    writer = RawStorageWriter(contract)

    df = pd.DataFrame([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
    res = writer.write_dataframe_batch(
        batch_id="raw_check_001",
        pipeline_id="pipeline_1",
        source_name="lade",
        source_type="static_dataset",
        dataset_group="delivery",
        df=df,
        original_filename="sample.csv",
    )
    assert verify_raw_checksum(res.metadata_path) is True

    # Multi-format parser verification (AC-03)
    assert len(parse_csv_bytes(b"col1,col2\n1,2\n3,4\n")) == 2
    assert parse_json_bytes(b'{"status": "ok"}')["status"] == "ok"
    pq_buf = tmp_path / "t.parquet"
    df.to_parquet(pq_buf, index=False)
    assert len(parse_parquet_bytes(pq_buf.read_bytes())) == 2
    html_rows = parse_html_table_or_links(b"<table><tr><th>City</th></tr><tr><td>Jilin</td></tr></table>")
    assert html_rows == [{"City": "Jilin"}]


def test_failure_isolation_and_extensibility(tmp_path: Path) -> None:
    """Verifies AC-09 (Pipeline 2 failure does not stop Pipeline 1) & AC-13 (Plug-in collector)."""
    contract = load_contract()
    runner = MultiSourcePipelineRunner(duckdb_path_override=tmp_path / "isolation.duckdb")
    try:
        failing = _FailingExternalCollector({"source_name": "broken_api", "pipeline_id": "pipeline_2"}, contract)
        plugin = _CustomPlugInCollector({"source_name": "custom_plugin", "pipeline_id": "pipeline_2"}, contract)
        summary: dict[str, Any] = runner.run_all(
            sample=True,
            run_pipeline_1=True,
            run_pipeline_2=True,
            custom_collectors_p2=[failing, plugin],
        )
        assert summary["pipeline_1"]["status"] == "completed"
        assert len(summary["pipeline_1"]["batches"]) >= 1
        assert summary["pipeline_2"]["status"] == "partial_completed"
        assert any(b["status"] == "loaded" for b in summary["pipeline_2"]["batches"])
    finally:
        runner.close()
