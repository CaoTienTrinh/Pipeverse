from __future__ import annotations

import polars as pl
import pytest

from app.cleaning.operations import apply_cleaning_steps
from app.contracts.models import CleaningStepModel


def test_multi_step_cleaning_pipeline() -> None:
    df = pl.DataFrame(
        {
            "product": ["  Coffee ", "Tea", "  Coffee ", "Milk", "Cocoa", "Matcha", "Latte"],
            "amount": [45.0, 50.0, 45.0, None, 48.0, 47.0, 9999.0],
            "note": ["a", "a", "a", "a", "a", "a", "a"],
        }
    )

    steps = [
        CleaningStepModel(action="normalize_column", column="product", strategy="trim"),
        CleaningStepModel(action="drop_duplicates"),
        CleaningStepModel(action="fill_missing", column="amount", strategy="median"),
        CleaningStepModel(action="handle_outliers", column="amount", strategy="clip_iqr"),
        CleaningStepModel(action="drop_columns", columns=["note"]),
    ]

    cleaned, report = apply_cleaning_steps(df, steps, note="Clean cafe data")
    assert report.rowsBefore == 7
    assert report.rowsAfter == 6  # duplicate "Coffee, 45.0, a" removed after trim
    assert report.colsBefore == 3
    assert report.colsAfter == 2
    assert "note" not in cleaned.columns
    assert cleaned["amount"].null_count() == 0
    assert float(cleaned["amount"].max()) < 9999.0  # type: ignore[arg-type]


def test_cleaning_mode_constant_and_guardrails() -> None:
    df = pl.DataFrame(
        {
            "city": ["HCM", "HCM", None, "HN"],
            "price_text": ["10,500", "20,000", "15,000", "30,000"],
        }
    )

    cleaned, _ = apply_cleaning_steps(
        df,
        [
            CleaningStepModel(action="fill_missing", column="city", strategy="mode"),
            CleaningStepModel(
                action="normalize_column", column="price_text", strategy="cast_numeric"
            ),
        ],
    )
    assert cleaned["city"].to_list() == ["HCM", "HCM", "HCM", "HN"]
    assert cleaned["price_text"].dtype == pl.Float64
    assert cleaned["price_text"].sum() == 75500.0

    with pytest.raises(ValueError, match="Cannot drop all columns"):
        apply_cleaning_steps(
            df,
            [CleaningStepModel(action="drop_columns", columns=["city", "price_text"])],
        )
