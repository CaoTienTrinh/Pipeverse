"""Invalid structural record handling (completely blank rows or corrupted WKT geometry)."""

from __future__ import annotations

import pandas as pd

META_COLS = {"source_file", "ingested_at", "batch_id", "row_number_in_file"}


def split_structurally_invalid_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if df.empty:
        return df, pd.DataFrame()

    data_cols = [c for c in df.columns if c not in META_COLS]
    all_blank = df[data_cols].isna().all(axis=1)

    if "geometry" in df.columns:
        bad_wkt = df["geometry"].isna() | (~df["geometry"].astype(str).str.upper().str.startswith("LINESTRING"))
        all_blank = all_blank | bad_wkt

    if not all_blank.any():
        return df, pd.DataFrame()

    rejected = df.loc[all_blank].copy()
    rejected["_reject_reason"] = "STRUCTURAL_CORRUPTION"
    valid = df.loc[~all_blank].copy()
    return valid, rejected
