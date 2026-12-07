# Mục đích: Phát hiện dòng thiếu trường bắt buộc (giữ nguyên các trường được phép null như GPS hoặc tên địa điểm OSM).

from __future__ import annotations

import pandas as pd


def split_missing_required_rows(
    df: pd.DataFrame,
    required_cols: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    present_req = [c for c in required_cols if c in df.columns]
    if not present_req or df.empty:
        return df, pd.DataFrame()

    missing_mask = df[present_req].isna().any(axis=1)
    if not missing_mask.any():
        return df, pd.DataFrame()

    rejected = df.loc[missing_mask].copy()
    rejected["_reject_reason"] = "MISSING_REQUIRED_FIELD"
    return df.loc[~missing_mask].copy(), rejected
