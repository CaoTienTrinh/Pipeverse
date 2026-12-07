# Mục đích: Kiểm tra các trường bắt buộc không được rỗng (bỏ qua các cột `nullable_by_design`).

from __future__ import annotations

from typing import Any

import pandas as pd


def check_required_fields(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    target_cols = schema_cfg.get("target_columns") or {}
    mandatory = [
        col
        for col, spec in target_cols.items()
        if not spec.get("nullable", True) and not spec.get("nullable_by_design", False) and col in df.columns
    ]
    if not mandatory:
        return df, pd.DataFrame()

    bad_mask = df[mandatory].isna().any(axis=1)
    if not bad_mask.any():
        return df, pd.DataFrame()

    bad = df.loc[bad_mask].copy()
    bad["_rule_violated"] = "REQUIRED_FIELDS"
    return df.loc[~bad_mask].copy(), bad
