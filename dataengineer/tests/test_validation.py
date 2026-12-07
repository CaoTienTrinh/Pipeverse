"""Unit tests for Task 5 (Transformation) & Task 6 (Validation Gate — AC-06, AC-07)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from dataengineer.common.config_loader import load_contract, load_yaml
from dataengineer.processing.cleaning import clean_dataset
from dataengineer.processing.transformation import epsg3857_to_wgs84, transform_dataset
from dataengineer.processing.validation import validate_dataset


def test_epsg3857_to_wgs84_hangzhou_reference() -> None:
    lng, lat = epsg3857_to_wgs84(13373499.140421594, 3538916.294798451)
    assert abs(float(lng) - 120.136187) < 1e-4
    assert abs(float(lat) - 30.274756) < 1e-4


def test_transformation_and_validation_quarantines_bad_records_and_preserves_nullable_gps() -> None:
    contract = load_contract()
    schema_cfg = load_yaml("dataengineer/configs/schemas/lade_delivery.yaml")
    rules_cfg = load_yaml("dataengineer/configs/rules/lade_rules.yaml")
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "lade_delivery_sample.csv"
    df_raw = pd.read_csv(fixture_path, dtype=str)

    # Inject 1 negative duration record (should be quarantined, 1/11 = 9.09% > 5% threshold -> batch_passed False!)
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
        batch_id="test_batch_01",
        source_file="lade_delivery_sample.csv",
    )

    # Verify nullable-by-design missing accept_gps on order 10002 is truthfully preserved as NaN + has_accept_gps=False
    row_10002 = trf.transformed_df.loc[trf.transformed_df["order_id"] == "10002"].iloc[0]
    assert bool(row_10002["has_accept_gps"]) is False
    assert pd.isna(row_10002["accept_gps_lng"])

    # Verify overnight rollover order 10005 (>24h, <=7d) is flagged, NOT dropped
    row_10005 = trf.transformed_df.loc[trf.transformed_df["order_id"] == "10005"].iloc[0]
    assert bool(row_10005["is_overnight_rollover"]) is True

    # Validation: 1 bad row out of 11 (9.09% > 5% batch_fail_threshold) -> batch_passed must be False!
    val_fail = validate_dataset(
        trf.transformed_df,
        dataset_type="delivery",
        schema_cfg=schema_cfg,
        rules_cfg=rules_cfg,
        contract=contract,
        run_id="run_test",
        batch_id="test_batch_01",
    )
    assert val_fail.batch_passed is False
    assert len(val_fail.invalid_df) == 1
    assert val_fail.invalid_df.iloc[0]["order_id"] == "99999"

    # Validation on clean 10 rows -> 0% fail rate -> batch_passed True!
    trf_clean = transform_dataset(
        cleaned.cleaned_df.loc[cleaned.cleaned_df["order_id"] != "99999"].copy(),
        dataset_type="delivery",
        contract=contract,
        batch_id="test_batch_02",
        source_file="lade_delivery_sample.csv",
    )
    val_ok = validate_dataset(
        trf_clean.transformed_df,
        dataset_type="delivery",
        schema_cfg=schema_cfg,
        rules_cfg=rules_cfg,
        contract=contract,
        run_id="run_test",
        batch_id="test_batch_02",
    )
    assert val_ok.batch_passed is True
    assert len(val_ok.valid_df) == 10
