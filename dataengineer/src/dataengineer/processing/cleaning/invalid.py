# Mục đích: Tách các dòng rỗng hoàn toàn hoặc chuỗi hình học đường bộ WKT bị hỏng cấu trúc.

from __future__ import annotations

import pandas as pd

META_COLS = {"source_file", "batch_id"}


def split_structurally_invalid_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    data_cols = [c for c in df.columns if c not in META_COLS]
    invalid_mask = df[data_cols].isna().all(axis=1)

    # Với bảng mạng lưới đường, cột geometry bắt buộc bắt đầu bằng từ khóa LINESTRING
    if "geometry" in df.columns:
        bad_wkt = df["geometry"].isna() | (~df["geometry"].astype(str).str.upper().str.startswith("LINESTRING"))
        invalid_mask = invalid_mask | bad_wkt

    if not invalid_mask.any():
        return df, pd.DataFrame()

    rejected = df.loc[invalid_mask].copy()
    rejected["_reject_reason"] = "STRUCTURAL_CORRUPTION"
    return df.loc[~invalid_mask].copy(), rejected
