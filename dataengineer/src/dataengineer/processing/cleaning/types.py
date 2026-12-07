"""Data type checking & coercion: reject unparseable numeric strings (e.g. 'twenty')."""

from __future__ import annotations

import pandas as pd


def split_invalid_numeric_rows(
    df: pd.DataFrame,
    numeric_cols: list[str],
    *,
    required_cols: set[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    req = required_cols or set()
    work = df.copy()
    bad_mask = pd.Series(False, index=work.index)

    for col in numeric_cols:
        if col not in work.columns:
            continue
        orig_not_na = work[col].notna()
        coerced = pd.to_numeric(work[col], errors="coerce")
        # Any non-null value that failed numeric parsing (e.g. "twenty") is invalid data!
        parse_failed = orig_not_na & coerced.isna()
        if col in req:
            parse_failed = parse_failed | coerced.isna()
        bad_mask = bad_mask | parse_failed
        work[col] = coerced

    if not bad_mask.any():
        return work, pd.DataFrame()

    rejected = df.loc[bad_mask].copy()
    rejected["_reject_reason"] = "INVALID_NUMERIC_TYPE"
    cleaned = work.loc[~bad_mask].copy()
    return cleaned, rejected
