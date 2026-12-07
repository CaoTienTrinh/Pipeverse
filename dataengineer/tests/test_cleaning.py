# Mục đích: Kiểm thử đơn vị cho Task 4 — Làm sạch dữ liệu & đối soát tổng số bản ghi không thất thoát (AC-05).

from __future__ import annotations

import pandas as pd

from dataengineer.processing.cleaning import clean_dataset


def test_cleaning_trims_whitespace_rejects_bad_types_and_reconciles() -> None:
    df_dirty = pd.DataFrame(
        [
            # Dòng hợp lệ có khoảng trắng thừa + thiếu accept_gps_lng theo thiết kế (nullable_by_design)
            {
                "city": "  Jilin  ",
                "order_id": " 1001 ",
                "courier_id": "501",
                "region_id": "1",
                "aoi_id": "10",
                "aoi_type": "1",
                "lng": "126.55",
                "lat": "43.84",
                "accept_gps_lng": "nan",
                "accept_time": "06-01 08:00:00",
                "delivery_time": "06-01 09:00:00",
                "ds": "0601",
            },
            # Bản sao trùng khóa (city, order_id=1001) nhưng delivery_time mới hơn -> giữ dòng này
            {
                "city": "Jilin",
                "order_id": "1001",
                "courier_id": "501",
                "region_id": "1",
                "aoi_id": "10",
                "aoi_type": "1",
                "lng": "126.55",
                "lat": "43.84",
                "accept_gps_lng": "126.54",
                "accept_time": "06-01 08:00:00",
                "delivery_time": "06-01 09:15:00",
                "ds": "0601",
            },
            # Cột số chứa chữ ("twenty") -> phải bị loại sang tập rejected, không gây sập pipeline
            {
                "city": "Jilin",
                "order_id": "1002",
                "courier_id": "twenty",
                "region_id": "1",
                "aoi_id": "10",
                "aoi_type": "1",
                "lng": "126.55",
                "lat": "43.84",
                "accept_gps_lng": "126.54",
                "accept_time": "06-01 08:00:00",
                "delivery_time": "06-01 09:00:00",
                "ds": "0601",
            },
            # Thiếu trường bắt buộc (order_id = "NULL") -> phải bị loại sang tập rejected
            {
                "city": "Jilin",
                "order_id": "NULL",
                "courier_id": "502",
                "region_id": "1",
                "aoi_id": "10",
                "aoi_type": "1",
                "lng": "126.55",
                "lat": "43.84",
                "accept_gps_lng": "nan",
                "accept_time": "06-01 08:00:00",
                "delivery_time": "06-01 09:00:00",
                "ds": "0601",
            },
        ]
    )

    outcome = clean_dataset(
        df_dirty,
        required_cols=["order_id", "courier_id", "region_id", "aoi_id", "lng", "lat", "accept_time", "delivery_time", "ds"],
        numeric_cols=["courier_id", "region_id", "aoi_id", "aoi_type", "lng", "lat"],
        dedup_key_cols=["city", "order_id"],
        order_by_col="delivery_time",
    )

    # Đối soát: 4 dòng vào == 1 dòng sạch + 1 dòng trùng bị loại + 2 dòng lỗi
    assert outcome.reconciled is True
    assert outcome.rows_input == 4
    assert outcome.rows_cleaned == 1
    assert outcome.rows_duplicates_removed == 1
    assert outcome.rows_rejected == 2
    assert outcome.cleaned_df.iloc[0]["city"] == "Jilin"
    assert outcome.cleaned_df.iloc[0]["delivery_time"] == "06-01 09:15:00"
