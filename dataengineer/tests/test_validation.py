# Mục đích: Kiểm thử đơn vị cho Task 5 (Transformation) & Task 6 (Validation Gate — AC-06, AC-07).

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from dataengineer.common.config_loader import load_contract, load_yaml
from dataengineer.processing.cleaning import clean_dataset
from dataengineer.processing.transformation import epsg3857_to_wgs84, transform_dataset
from dataengineer.processing.validation import validate_dataset


def test_epsg3857_to_wgs84_hangzhou_reference() -> None:
    # Kiểm chứng công thức quy đổi tọa độ đường bộ EPSG:3857 sang kinh/vĩ độ WGS84 tại Hàng Châu
    lng, lat = epsg3857_to_wgs84(13373499.140421594, 3538916.294798451)
    assert abs(float(lng) - 120.136187) < 1e-4
    assert abs(float(lat) - 30.274756) < 1e-4


def test_transformation_and_validation_quarantines_bad_records_and_preserves_nullable_gps() -> None:
    contract = load_contract()
    schema_cfg = load_yaml("dataengineer/configs/schemas/lade_delivery.yaml")
    rules_cfg = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "lade_delivery_sample.csv"
    df_raw = pd.read_csv(fixture_path, dtype=str)

    # Bơm 1 bản ghi có thời gian giao nhỏ hơn thời gian nhận (1/11 = 9.09% > ngưỡng 5% -> Batch phải bị từ chối)
    bad_row = df_raw.iloc[[0]].copy()
    bad_row["order_id"] = "99999"
    bad_row["delivery_time"] = "06-01 07:00:00"
    df_with_bad = pd.concat([df_raw, bad_row], ignore_index=True)

    cleaned = clean_dataset(
        df_with_bad,
        required_cols=["order_id", "courier_id", "region_id", "aoi_id", "lng", "lat", "accept_time", "delivery_time", "ds"],
        numeric_cols=["courier_id", "region_id", "aoi_id", "aoi_type", "lng", "lat"],
        dedup_key_cols=["city", "order_id"],
        order_by_col="delivery_time",
    )
    trf = transform_dataset(
        cleaned.cleaned_df,
        dataset_type="delivery",
        contract=contract,
        batch_id="lade_delivery_test_20261208_000001",
        source_file="lade_delivery_sample.csv",
    )

    # Xác nhận cột `ds` đã được chuyển hẳn sang `order_date` kiểu DATE chuẩn SQL và thời gian gắn múi giờ Asia/Shanghai (+08:00)
    assert "ds" not in trf.transformed_df.columns
    assert "accept_time" in trf.transformed_df.columns
    assert "delivery_time" in trf.transformed_df.columns
    assert str(trf.transformed_df["accept_time"].dt.tz) == "Asia/Shanghai"
    assert str(trf.transformed_df["delivery_time"].dt.tz) == "Asia/Shanghai"
    assert trf.transformed_df.iloc[0]["order_date"] == date(2022, 6, 1)

    # Kiểm tra cột GPS thiếu theo thiết kế trên đơn 10002 vẫn giữ nguyên NaN kèm cờ has_accept_gps=False
    row_10002 = trf.transformed_df.loc[trf.transformed_df["order_id"] == "10002"].iloc[0]
    assert bool(row_10002["has_accept_gps"]) is False
    assert bool(row_10002["has_delivery_gps"]) is True
    assert pd.isna(row_10002["accept_gps_lng"])

    # Kiểm tra đơn giao qua đêm 10005 (>24h, <=7 ngày) được gắn cờ is_overnight_rollover thay vì bị xóa nhầm
    row_10005 = trf.transformed_df.loc[trf.transformed_df["order_id"] == "10005"].iloc[0]
    assert bool(row_10005["is_overnight_rollover"]) is True

    # Kiểm định lô chứa dòng lỗi 99999 (9.09% > ngưỡng 5%) -> batch_passed phải bằng False
    val_fail = validate_dataset(
        trf.transformed_df,
        dataset_type="delivery",
        schema_cfg=schema_cfg,
        rules_cfg=rules_cfg,
        contract=contract,
        batch_id="lade_delivery_test_20261208_000001",
    )
    assert val_fail.batch_passed is False
    assert len(val_fail.invalid_df) == 1
    assert val_fail.invalid_df.iloc[0]["order_id"] == "99999"

    # Kiểm định lô 10 dòng sạch (0% lỗi) -> batch_passed bằng True
    trf_clean = transform_dataset(
        cleaned.cleaned_df.loc[cleaned.cleaned_df["order_id"] != "99999"].copy(),
        dataset_type="delivery",
        contract=contract,
        batch_id="lade_delivery_test_20261208_000002",
        source_file="lade_delivery_sample.csv",
    )
    val_ok = validate_dataset(
        trf_clean.transformed_df,
        dataset_type="delivery",
        schema_cfg=schema_cfg,
        rules_cfg=rules_cfg,
        contract=contract,
        batch_id="lade_delivery_test_20261208_000002",
    )
    assert val_ok.batch_passed is True
    assert len(val_ok.valid_df) == 10
