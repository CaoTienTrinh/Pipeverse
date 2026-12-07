# Mục đích: Kiểm thử chấp nhận cho chống trùng lặp Warehouse (AC-14), chống trùng lặp khi Crawl nhiều lần (OSM & Open-Meteo),
# cô lập lỗi (AC-09), mở rộng nguồn mới (AC-13), mã băm SHA-256 (AC-04) và đa định dạng (AC-03).

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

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
from dataengineer.pipeline_2_external.sources.openstreetmap import OpenStreetMapCollector
from dataengineer.pipeline_2_external.sources.weather import WeatherCollector
from dataengineer.processing.runner import MultiSourcePipelineRunner
from dataengineer.processing.transformation import transform_dataset
from dataengineer.raw_storage.writer import RawStorageWriter
from dataengineer.warehouse.connection import WarehouseConnection
from dataengineer.warehouse.loader import WarehouseLoader


class _FailingExternalCollector(BaseCollector):
    # Giả lập một nguồn API bên ngoài bị sập để kiểm chứng cô lập lỗi AC-09

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        raise RuntimeError("Simulated external API outage")


class _CustomPlugInCollector(BaseCollector):
    # Giả lập việc cắm thêm nguồn thu thập mới mà không cần sửa các collector cũ (AC-13)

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
                batch_id=generate_batch_id("custom_plugin", "jilin"),
                pipeline_id="pipeline_2",
                source_name="openstreetmap",
                source_type="plugin_api",
                dataset_group="geographic_data",
                df=df,
                original_filename="plugin.json",
            )
        ]


def test_warehouse_upsert_idempotency_1000_then_800_overlap_200_new(tmp_path: Path) -> None:
    # Kiểm chứng kịch bản chuẩn: nạp 1.000 dòng, sau đó nạp tiếp 800 dòng trùng + 200 dòng mới -> tổng bảng đúng 1.200 dòng (AC-14)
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
            batch_id=f"lade_delivery_b{start_id}_{end_id}",
            source_file="delivery_jl.csv",
        ).transformed_df

    try:
        # Lần 1: nạp 1.000 bản ghi (1..1000)
        batch1 = _make_orders(1, 1000)
        rep1 = loader.load_validated_batch(
            batch1,
            batch_id="lade_delivery_batch1_20261207_000001",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep1["rows_inserted"] == 1000
        assert rep1["table_total_after"] == 1000

        # Lần 2: nạp 800 bản ghi trùng (201..1000) + 200 bản ghi mới (1001..1200) -> tổng phải đúng 1.200
        batch2 = _make_orders(201, 1200)
        rep2 = loader.load_validated_batch(
            batch2,
            batch_id="lade_delivery_batch2_20261207_000002",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep2["rows_inserted"] == 200
        assert rep2["rows_updated"] == 800
        assert rep2["table_total_after"] == 1200
        assert rep2["reconciled"] is True

        # Lần 3: chạy lại y hệt batch2 -> số bản ghi thêm mới bằng 0, tổng bảng giữ nguyên 1.200
        rep3 = loader.load_validated_batch(
            batch2,
            batch_id="lade_delivery_batch2_rerun_20261207_000003",
            target_schema="source_lade",
            target_table="delivery_data",
            pk_cols=["city_std", "order_id"],
        )
        assert rep3["rows_inserted"] == 0
        assert rep3["table_total_after"] == 1200
    finally:
        conn.close()


def _make_isolated_contract(tmp_path: Path) -> tuple[dict[str, Any], Path]:
    # Tạo bản sao contract.yaml trỏ toàn bộ thư mục ghi tạm vào `tmp_path` để test không làm bẩn dữ liệu thật
    contract = copy.deepcopy(load_contract())
    for key in (
        "manifest_dir",
        "raw_storage_dir",
        "processed_cleaned_dir",
        "processed_transformed_dir",
        "processed_valid_dir",
        "quarantine_dir",
        "reports_dir",
        "selected_dir",
        "logs_dir",
    ):
        contract["storage_paths"][key] = (tmp_path / key).as_posix()
    contract["storage_paths"]["duckdb_warehouse_path"] = (tmp_path / "test_dwh.duckdb").as_posix()
    cfg_path = tmp_path / "contract.yaml"
    cfg_path.write_text(yaml.safe_dump(contract, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return contract, cfg_path


def test_crawl_osm_and_open_meteo_warehouse_deduplication(tmp_path: Path) -> None:
    # Kiểm chứng cơ chế cào dữ liệu lặp lại trên OpenStreetMap Overpass & Open-Meteo:
    # Không chặn ở tầng API, khử trùng nội bộ trong JSON và chống trùng lặp tuyệt đối ở tầng Data Warehouse
    contract, cfg_path = _make_isolated_contract(tmp_path)
    runner = MultiSourcePipelineRunner(cfg_path)
    writer = RawStorageWriter(contract)

    try:
        # --- 1. Kiểm chứng OpenStreetMap Overpass API: cào 2 lần liên tiếp có phần tử trùng ---
        osm_payload_1 = {
            "elements": [
                {"type": "node", "id": 9001, "lat": 43.840, "lon": 126.550, "tags": {"amenity": "post_office", "name": "Jilin Post"}},
                # Cùng node 9001 xuất hiện lặp lại trong kết quả JSON -> khử trùng nội bộ còn 1 dòng
                {"type": "node", "id": 9001, "lat": 43.840, "lon": 126.550, "tags": {"amenity": "post_office", "name": "Jilin Post"}},
                {"type": "node", "id": 9002, "lat": 43.842, "lon": 126.555, "tags": {"shop": "convenience", "name": "Mart A"}},
            ]
        }
        df_osm_1 = OpenStreetMapCollector.extract_elements(osm_payload_1, "Jilin")
        assert len(df_osm_1) == 2

        rb_osm_1 = writer.write_dataframe_batch(
            batch_id=generate_batch_id("openstreetmap", "jilin"),
            pipeline_id="pipeline_2",
            source_name="openstreetmap",
            source_type="public_api",
            dataset_group="geographic_data",
            df=df_osm_1,
            original_filename="response.json",
        )
        out_osm_1 = runner.process_raw_batch(rb_osm_1)
        assert out_osm_1["status"] == "loaded"
        assert out_osm_1["load_report"]["rows_inserted"] == 2
        assert out_osm_1["load_report"]["table_total_after"] == 2

        # Kiểm tra đủ chuỗi 5 trạng thái thành công của một Batch trong `batch_status_registry.json`
        history_statuses = [h["status"] for h in (runner.status_tracker.get(rb_osm_1.batch_id) or {}).get("history", [])]
        assert history_statuses == ["stored", "cleaned", "transformed", "validated", "loaded"]

        # Cào OSM lần 2: trùng 2 node cũ (9001, 9002) + thêm 1 node mới (9003) -> Warehouse chỉ có đúng 3 node duy nhất
        osm_payload_2 = {
            "elements": [
                {"type": "node", "id": 9001, "lat": 43.840, "lon": 126.550, "tags": {"amenity": "post_office", "name": "Jilin Post Updated"}},
                {"type": "node", "id": 9002, "lat": 43.842, "lon": 126.555, "tags": {"shop": "convenience", "name": "Mart A"}},
                {"type": "node", "id": 9003, "lat": 43.845, "lon": 126.560, "tags": {"shop": "supermarket", "name": "Super B"}},
            ]
        }
        rb_osm_2 = writer.write_dataframe_batch(
            batch_id=generate_batch_id("openstreetmap", "jilin"),
            pipeline_id="pipeline_2",
            source_name="openstreetmap",
            source_type="public_api",
            dataset_group="geographic_data",
            df=OpenStreetMapCollector.extract_elements(osm_payload_2, "Jilin"),
            original_filename="response.json",
        )
        out_osm_2 = runner.process_raw_batch(rb_osm_2)
        assert out_osm_2["load_report"]["rows_inserted"] == 1
        assert out_osm_2["load_report"]["rows_updated"] == 2
        assert out_osm_2["load_report"]["table_total_after"] == 3

        # Xác nhận `source_lade.lade_osm_combined` là bảng tổng hợp vật lý (BASE TABLE) để Backend query nhanh
        tbl_type = runner.conn.query_scalar(
            "SELECT table_type FROM information_schema.tables "
            "WHERE table_schema = 'source_lade' AND table_name = 'lade_osm_combined'"
        )
        assert str(tbl_type).upper() == "BASE TABLE"

        # --- 2. Kiểm chứng Open-Meteo API: cào 2 lần liên tiếp có khung giờ trùng ---
        w_payload_1 = {
            "hourly": {
                "time": ["2022-06-01T08:00", "2022-06-01T09:00"],
                "temperature_2m": [21.5, 22.8],
                "relative_humidity_2m": [65.0, 62.0],
                "precipitation": [0.0, 1.2],
                "wind_speed_10m": [10.5, 12.0],
            }
        }
        rb_w_1 = writer.write_dataframe_batch(
            batch_id=generate_batch_id("weather", "jilin"),
            pipeline_id="pipeline_2",
            source_name="weather",
            source_type="public_api",
            dataset_group="weather_data",
            df=WeatherCollector.extract_hourly_records(w_payload_1, "Jilin"),
            original_filename="weather_response.json",
        )
        out_w_1 = runner.process_raw_batch(rb_w_1)
        assert out_w_1["load_report"]["rows_inserted"] == 2
        assert out_w_1["load_report"]["table_total_after"] == 2

        # Cào Open-Meteo lần 2: trùng 2 giờ cũ (08:00, 09:00) + thêm 1 giờ mới (10:00) -> tổng bảng đúng 3 dòng giờ
        w_payload_2 = {
            "hourly": {
                "time": ["2022-06-01T08:00", "2022-06-01T09:00", "2022-06-01T10:00"],
                "temperature_2m": [21.5, 22.8, 24.1],
                "relative_humidity_2m": [65.0, 62.0, 58.0],
                "precipitation": [0.0, 1.2, 0.0],
                "wind_speed_10m": [10.5, 12.0, 11.2],
            }
        }
        rb_w_2 = writer.write_dataframe_batch(
            batch_id=generate_batch_id("weather", "jilin"),
            pipeline_id="pipeline_2",
            source_name="weather",
            source_type="public_api",
            dataset_group="weather_data",
            df=WeatherCollector.extract_hourly_records(w_payload_2, "Jilin"),
            original_filename="weather_response.json",
        )
        out_w_2 = runner.process_raw_batch(rb_w_2)
        assert out_w_2["load_report"]["rows_inserted"] == 1
        assert out_w_2["load_report"]["rows_updated"] == 2
        assert out_w_2["load_report"]["table_total_after"] == 3
    finally:
        runner.close()


def test_raw_storage_immutability_and_multiformat_parsers(tmp_path: Path) -> None:
    # Kiểm chứng AC-03 (hỗ trợ CSV, JSON, Parquet, HTML) và AC-04 (bảo toàn mã băm SHA-256 file gốc)
    contract = copy.deepcopy(load_contract())
    contract["storage_paths"]["raw_storage_dir"] = (tmp_path / "raw_storage").as_posix()
    writer = RawStorageWriter(contract)

    df = pd.DataFrame([{"a": 1, "b": "x"}, {"a": 2, "b": "y"}])
    res = writer.write_dataframe_batch(
        batch_id=generate_batch_id("lade", "raw_check"),
        pipeline_id="pipeline_1",
        source_name="lade",
        source_type="static_dataset",
        dataset_group="delivery",
        df=df,
        original_filename="sample.csv",
    )
    assert verify_raw_checksum(res.metadata_path) is True

    assert len(parse_csv_bytes(b"col1,col2\n1,2\n3,4\n")) == 2
    assert parse_json_bytes(b'{"status": "ok"}')["status"] == "ok"
    pq_buf = tmp_path / "t.parquet"
    df.to_parquet(pq_buf, index=False)
    assert len(parse_parquet_bytes(pq_buf.read_bytes())) == 2
    html_rows = parse_html_table_or_links(b"<table><tr><th>City</th></tr><tr><td>Jilin</td></tr></table>")
    assert html_rows == [{"City": "Jilin"}]


def test_failure_isolation_and_extensibility(tmp_path: Path) -> None:
    # Kiểm chứng AC-09 (nguồn hỏng ở Pipeline 2 không làm dừng Pipeline 1) & AC-13 (mở rộng nguồn plug-in)
    contract, cfg_path = _make_isolated_contract(tmp_path)
    runner = MultiSourcePipelineRunner(cfg_path)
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
        # Xác nhận bảng tổng hợp vật lý `source_lade.lade_osm_combined` đã được tự động làm mới sau run_all()
        assert int(runner.conn.query_scalar("SELECT COUNT(*) FROM source_lade.lade_osm_combined") or 0) > 0
    finally:
        runner.close()
