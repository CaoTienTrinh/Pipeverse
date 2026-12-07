"""Text cleaning: trim whitespace and canonicalize stringified null tokens."""

from __future__ import annotations

import pandas as pd

NULL_TOKENS = {"", "nan", "none", "null", "na", "n/a", "<na>"}


def normalize_text_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            stripped = out[col].astype("string").str.strip()
            mask_null = stripped.str.lower().isin(NULL_TOKENS)
            out[col] = stripped.mask(mask_null, pd.NA)
    return out
