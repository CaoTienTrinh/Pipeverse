# Mục đích: Cắt khoảng trắng thừa ở hai đầu chuỗi và đưa các ký hiệu rỗng ('nan', 'NULL') về NA chuẩn.

from __future__ import annotations

import pandas as pd

NULL_TOKENS = {"", "nan", "none", "null", "na", "n/a", "<na>"}


def normalize_text_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            stripped = out[col].astype("string").str.strip()
            out[col] = stripped.mask(stripped.str.lower().isin(NULL_TOKENS), pd.NA)
    return out
