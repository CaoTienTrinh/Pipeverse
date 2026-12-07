# Mục đích: Đảm bảo khóa chính (Primary Key) không bị trùng lặp trước khi nạp vào Data Warehouse.

from __future__ import annotations

from typing import Any

import pandas as pd


def check_primary_key_uniqueness(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    pk_cols = [c for c in (schema_cfg.get("primary_key") or []) if c in df.columns]
    if df.empty or not pk_cols:
        return df, pd.DataFrame()

    dup_mask = df.duplicated(subset=pk_cols, keep="last")
    if not dup_mask.any():
        return df, pd.DataFrame()

    bad = df.loc[dup_mask].copy()
    bad["_rule_violated"] = "PRIMARY_KEY_UNIQUE"
    return df.loc[~dup_mask].copy(), bad
