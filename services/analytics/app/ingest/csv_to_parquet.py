from __future__ import annotations

from pathlib import Path

import polars as pl


def convert_csv_to_parquet(csv_path: Path, parquet_path: Path) -> tuple[pl.DataFrame, int]:
    """Read a CSV file with Polars (UTF-8 / BOM tolerant) and write Parquet."""
    df = pl.read_csv(
        csv_path,
        infer_schema_length=10_000,
        try_parse_dates=True,
        ignore_errors=True,
        encoding="utf8-lossy",
    )
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression="zstd")
    return df, parquet_path.stat().st_size
