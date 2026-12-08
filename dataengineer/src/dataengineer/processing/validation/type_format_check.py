# Mục đích: Kiểm tra định dạng kiểu thời gian TIMESTAMPTZ/TIMESTAMP và kiểu ngày DATE chuẩn SQL.

from __future__ import annotations

from typing import Any

import pandas as pd


def check_types_and_formats(
    df: pd.DataFrame,
    schema_cfg: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    bad_mask = pd.Series(False, index=df.index)
    target_cols = schema_cfg.get("target_columns") or {}

    for col, spec in target_cols.items():
        if col not in df.columns:
            continue
        dtype = str(spec.get("dtype", ""))
        if dtype in ("timestamp", "timestamptz", "date") and not bool(spec.get("nullable", True)):
            bad_mask = bad_mask | pd.to_datetime(df[col], errors="coerce").isna()

    if not bad_mask.any():
        return df, pd.DataFrame()

    bad = df.loc[bad_mask].copy()
    bad["_rule_violated"] = "TYPE_FORMAT_CHECK"
    return df.loc[~bad_mask].copy(), bad
