from __future__ import annotations

import math
from typing import Any

import polars as pl

from app.contracts.models import CleaningExecutionReport, CleaningStepModel


def _require_col(df: pl.DataFrame, col: str | None, action: str) -> str:
    if not col:
        raise ValueError(f"Action '{action}' requires a target column")
    if col not in df.columns:
        raise ValueError(f"Column '{col}' not found in dataset")
    return col


def _cast_constant(dtype: pl.DataType, val: Any) -> Any:
    if val is None:
        return None
    if dtype == pl.Boolean:
        if isinstance(val, bool):
            return val
        return str(val).strip().lower() in {"true", "1", "yes", "co", "có"}
    if dtype.is_integer():
        return int(float(val))
    if dtype.is_float():
        return float(val)
    return str(val)


def _apply_single_step(df: pl.DataFrame, step: CleaningStepModel) -> pl.DataFrame:
    action = step.action

    if action == "drop_duplicates":
        subset: list[str] | None = None
        if step.columns:
            missing_cols = [c for c in step.columns if c not in df.columns]
            if missing_cols:
                raise ValueError(f"Columns not found: {', '.join(missing_cols)}")
            subset = step.columns
        elif step.column:
            _require_col(df, step.column, action)
            subset = [step.column]
        return df.unique(subset=subset, maintain_order=True)

    if action == "drop_columns":
        targets = list(step.columns or ([] if not step.column else [step.column]))
        if not targets:
            raise ValueError("Action 'drop_columns' requires at least one column")
        for c in targets:
            if c not in df.columns:
                raise ValueError(f"Column '{c}' not found in dataset")
        if len(df.columns) - len(set(targets)) < 1:
            raise ValueError("Cannot drop all columns from dataset")
        return df.drop(targets)

    if action == "fill_missing":
        col = _require_col(df, step.column, action)
        strategy = step.strategy or "median"
        series = df[col]

        if strategy == "drop_rows":
            return df.drop_nulls(subset=[col])

        if strategy == "forward_fill":
            return df.with_columns(pl.col(col).forward_fill().backward_fill())

        if strategy == "constant":
            casted = _cast_constant(series.dtype, step.constantValue)
            return df.with_columns(pl.col(col).fill_null(pl.lit(casted)))

        non_null = series.drop_nulls()
        if non_null.len() == 0:
            return df

        if strategy in ("mean", "median"):
            if not series.dtype.is_numeric():
                raise ValueError(
                    f"Strategy '{strategy}' only applies to numeric columns ('{col}' is {series.dtype})"
                )
            fill_val = (
                float(non_null.mean())  # type: ignore[arg-type]
                if strategy == "mean"
                else float(non_null.median())  # type: ignore[arg-type]
            )
            if not math.isfinite(fill_val):
                return df
            if series.dtype.is_integer():
                return df.with_columns(pl.col(col).fill_null(round(fill_val)))
            return df.with_columns(pl.col(col).fill_null(round(fill_val, 4)))

        if strategy == "mode":
            modes = non_null.mode()
            if modes.len() == 0:
                return df
            return df.with_columns(pl.col(col).fill_null(modes[0]))

        raise ValueError(f"Unsupported fill_missing strategy: {strategy}")

    if action == "handle_outliers":
        col = _require_col(df, step.column, action)
        series = df[col]
        if not series.dtype.is_numeric():
            raise ValueError(f"Action 'handle_outliers' requires numeric column ('{col}')")

        non_null = series.cast(pl.Float64, strict=False).drop_nulls()
        if non_null.len() < 4:
            return df

        q1 = float(non_null.quantile(0.25))  # type: ignore[arg-type]
        q3 = float(non_null.quantile(0.75))  # type: ignore[arg-type]
        iqr = q3 - q1
        if iqr <= 0:
            return df

        lo = q1 - 1.5 * iqr
        hi = q3 + 1.5 * iqr
        strategy = step.strategy or "clip_iqr"

        if strategy == "clip_iqr":
            if series.dtype.is_integer():
                return df.with_columns(
                    pl.col(col).clip(math.floor(lo), math.ceil(hi))
                )
            return df.with_columns(pl.col(col).clip(lo, hi))

        if strategy == "remove_iqr":
            return df.filter(
                pl.col(col).is_null() | ((pl.col(col) >= lo) & (pl.col(col) <= hi))
            )

        raise ValueError(f"Unsupported handle_outliers strategy: {strategy}")

    if action == "normalize_column":
        col = _require_col(df, step.column, action)
        strategy = step.strategy or "trim"

        if strategy == "trim":
            return df.with_columns(pl.col(col).cast(pl.Utf8).str.strip_chars().alias(col))
        if strategy == "lowercase":
            return df.with_columns(
                pl.col(col).cast(pl.Utf8).str.strip_chars().str.to_lowercase().alias(col)
            )
        if strategy == "uppercase":
            return df.with_columns(
                pl.col(col).cast(pl.Utf8).str.strip_chars().str.to_uppercase().alias(col)
            )
        if strategy == "cast_numeric":
            return df.with_columns(
                pl.col(col)
                .cast(pl.Utf8)
                .str.strip_chars()
                .str.replace_all(",", "")
                .cast(pl.Float64, strict=False)
                .alias(col)
            )
        if strategy == "cast_datetime":
            if df[col].dtype in (pl.Datetime, pl.Date):
                return df
            return df.with_columns(
                pl.col(col).cast(pl.Utf8).str.strip_chars().str.to_datetime(strict=False).alias(col)
            )

        raise ValueError(f"Unsupported normalize_column strategy: {strategy}")

    raise ValueError(f"Unsupported cleaning action: {action}")


def apply_cleaning_steps(
    df: pl.DataFrame,
    steps: list[CleaningStepModel],
    note: str | None = None,
) -> tuple[pl.DataFrame, CleaningExecutionReport]:
    if not steps:
        raise ValueError("At least one cleaning step must be provided")

    rows_before, cols_before = df.shape
    current = df
    for step in steps:
        current = _apply_single_step(current, step)

    rows_after, cols_after = current.shape
    report = CleaningExecutionReport(
        steps=steps,
        note=note,
        rowsBefore=rows_before,
        rowsAfter=rows_after,
        colsBefore=cols_before,
        colsAfter=cols_after,
    )
    return current, report
