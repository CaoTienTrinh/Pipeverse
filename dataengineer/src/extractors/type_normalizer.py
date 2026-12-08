from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any

import pandas as pd
import polars as pl

from src.extractors.file_detector import CanonicalFileType
from src.extractors.schema_extractor import ExtractedSchema, NormalizedDtype

_POLARS_TYPE_MAP: dict[NormalizedDtype, pl.DataType] = {
    "int64": pl.Int64,
    "float64": pl.Float64,
    "string": pl.Utf8,
    "boolean": pl.Boolean,
    "date": pl.Date,
    "datetime": pl.Datetime,
}


def _build_cast_expressions(schema: ExtractedSchema, existing_cols: list[str]) -> list[pl.Expr]:
    """Build non-destructive casting expressions (strict=False preserves 100% of rows)."""
    col_map = {c.name: c.normalized_dtype for c in schema.columns}
    exprs: list[pl.Expr] = []
    for raw_col in existing_cols:
        clean_name = raw_col.strip()
        target_norm = col_map.get(clean_name, "string")
        target_pl = _POLARS_TYPE_MAP[target_norm]
        exprs.append(pl.col(raw_col).cast(target_pl, strict=False).alias(clean_name))
    return exprs


def normalize_and_write_parquet(
    source_path: str | Path,
    *,
    canonical_file_type: CanonicalFileType,
    schema: ExtractedSchema,
    target_parquet_path: str | Path,
    limit_rows: int | None = None,
) -> dict[str, Any]:
    """
    Preserve 100% of original rows (no deduplication, no imputation, no row filtering).
    Only normalizes column names (strip) and physical dtypes according to ExtractedSchema,
    then writes zstd-compressed Parquet.
    """
    src = Path(source_path)
    out = Path(target_parquet_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    delimiter = "\t" if schema.file_metadata.delimiter == "\\t" else (schema.file_metadata.delimiter or ",")

    if canonical_file_type in ("csv", "tsv"):
        lf = pl.scan_csv(
            src,
            separator=delimiter,
            ignore_errors=True,
            infer_schema_length=2000,
        )
        if limit_rows is not None and limit_rows > 0:
            lf = lf.head(limit_rows)
        col_names = lf.collect_schema().names()
        lf = lf.select(_build_cast_expressions(schema, col_names))
        lf.sink_parquet(out, compression="zstd")

    elif canonical_file_type == "parquet":
        lf = pl.scan_parquet(src)
        if limit_rows is not None and limit_rows > 0:
            lf = lf.head(limit_rows)
        col_names = lf.collect_schema().names()
        lf = lf.select(_build_cast_expressions(schema, col_names))
        lf.sink_parquet(out, compression="zstd")

    elif canonical_file_type == "jsonl":
        lf = pl.scan_ndjson(src, infer_schema_length=2000)
        if limit_rows is not None and limit_rows > 0:
            lf = lf.head(limit_rows)
        col_names = lf.collect_schema().names()
        lf = lf.select(_build_cast_expressions(schema, col_names))
        lf.sink_parquet(out, compression="zstd")

    elif canonical_file_type == "json":
        df = pl.read_json(src)
        if limit_rows is not None and limit_rows > 0:
            df = df.head(limit_rows)
        df = df.select(_build_cast_expressions(schema, df.columns))
        df.write_parquet(out, compression="zstd")

    elif canonical_file_type == "pickle_df":
        with src.open("rb") as fh:
            obj = pickle.load(fh)  # noqa: S301
        if isinstance(obj, pl.DataFrame):
            df = obj
        elif isinstance(obj, pd.DataFrame):
            pd_df = obj.head(limit_rows) if (limit_rows is not None and limit_rows > 0) else obj
            pd_df = pd_df.reset_index(drop=True)
            for c in pd_df.columns:
                if pd_df[c].dtype == "object":
                    pd_df[c] = pd_df[c].astype("string")
            df = pl.from_pandas(pd_df)
        else:
            raise ValueError(f"Unsupported pickled object: {type(obj).__name__}")
        if limit_rows is not None and limit_rows > 0:
            df = df.head(limit_rows)
        df = df.select(_build_cast_expressions(schema, df.columns))
        df.write_parquet(out, compression="zstd")

    else:
        raise ValueError(f"Unsupported canonical_file_type: {canonical_file_type}")

    row_count = int(pl.scan_parquet(out).select(pl.len()).collect().item())
    col_count = len(pl.scan_parquet(out).collect_schema().names())
    return {
        "rows": row_count,
        "cols": col_count,
        "parquet_size_bytes": out.stat().st_size,
    }
