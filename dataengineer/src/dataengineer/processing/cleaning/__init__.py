"""Task 4 — Data Cleaning Engine enforcing strict row reconciliation (AC-05)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from .duplicates import deduplicate_by_business_key
from .invalid import split_structurally_invalid_rows
from .missing import split_missing_required_rows
from .text import normalize_text_columns
from .types import split_invalid_numeric_rows


@dataclass
class CleaningOutcome:
    cleaned_df: pd.DataFrame
    rejected_df: pd.DataFrame
    rows_input: int
    rows_cleaned: int
    rows_rejected: int
    rows_duplicates_removed: int
    reconciled: bool
    breakdown: dict[str, int]


def clean_dataset(
    df: pd.DataFrame,
    *,
    required_cols: list[str],
    numeric_cols: list[str],
    dedup_key_cols: list[str],
    order_by_col: str | None = None,
) -> CleaningOutcome:
    rows_input = len(df)
    if df.empty:
        return CleaningOutcome(
            cleaned_df=df.copy(),
            rejected_df=df.copy(),
            rows_input=0,
            rows_cleaned=0,
            rows_rejected=0,
            rows_duplicates_removed=0,
            reconciled=True,
            breakdown={"invalid_structure": 0, "missing_required": 0, "invalid_numeric": 0, "duplicates": 0},
        )

    work = normalize_text_columns(df)
    rejected_parts: list[pd.DataFrame] = []

    work, rej_struct = split_structurally_invalid_rows(work)
    if not rej_struct.empty:
        rejected_parts.append(rej_struct)

    work, rej_missing = split_missing_required_rows(work, required_cols)
    if not rej_missing.empty:
        rejected_parts.append(rej_missing)

    work, rej_num = split_invalid_numeric_rows(work, numeric_cols, required_cols=set(required_cols))
    if not rej_num.empty:
        rejected_parts.append(rej_num)

    work, dup_removed = deduplicate_by_business_key(work, dedup_key_cols, order_by_col=order_by_col)

    rejected_df = pd.concat(rejected_parts, ignore_index=True) if rejected_parts else pd.DataFrame()
    rows_cleaned = len(work)
    rows_rejected = len(rejected_df)
    reconciled = rows_input == (rows_cleaned + rows_rejected + dup_removed)

    return CleaningOutcome(
        cleaned_df=work,
        rejected_df=rejected_df,
        rows_input=rows_input,
        rows_cleaned=rows_cleaned,
        rows_rejected=rows_rejected,
        rows_duplicates_removed=dup_removed,
        reconciled=reconciled,
        breakdown={
            "invalid_structure": len(rej_struct),
            "missing_required": len(rej_missing),
            "invalid_numeric": len(rej_num),
            "duplicates": dup_removed,
        },
    )
