"""Business-key duplicate detection & deterministic deduplication."""

from __future__ import annotations

import pandas as pd


def deduplicate_by_business_key(
    df: pd.DataFrame,
    key_cols: list[str],
    *,
    order_by_col: str | None = None,
) -> tuple[pd.DataFrame, int]:
    present_keys = [k for k in key_cols if k in df.columns]
    if df.empty or not present_keys:
        return df, 0

    work = df.copy()
    if order_by_col and order_by_col in work.columns:
        work = work.sort_values(by=order_by_col, ascending=True, na_position="first")

    before = len(work)
    deduped = work.drop_duplicates(subset=present_keys, keep="last").reset_index(drop=True)
    removed = before - len(deduped)
    return deduped, removed
