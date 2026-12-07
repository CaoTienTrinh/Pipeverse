# Mục đích: Task 4 — Làm sạch dữ liệu và đảm bảo đối soát: Đầu vào = Đã làm sạch + Bị từ chối + Trùng bị loại (AC-05).

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .duplicates import deduplicate_by_business_key
from .invalid import split_structurally_invalid_rows
from .missing import split_missing_required_rows
from .text import normalize_text_columns
from .types import split_invalid_numeric_rows


@dataclass
class CleaningOutcome:
    # Kết quả làm sạch kèm các chỉ số đối soát số lượng bản ghi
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

    # Bước 1: Cắt khoảng trắng thừa và chuẩn hóa các chuỗi rỗng ('nan', 'NULL', '') về giá trị thiếu chuẩn
    work = normalize_text_columns(df)
    rejected_parts: list[pd.DataFrame] = []

    # Bước 2: Tách các dòng rỗng hoàn toàn hoặc hỏng cấu trúc hình học WKT
    work, rej_struct = split_structurally_invalid_rows(work)
    if not rej_struct.empty:
        rejected_parts.append(rej_struct)

    # Bước 3: Tách các dòng thiếu trường bắt buộc (không đụng tới các cột được phép null như GPS lấy hàng)
    work, rej_missing = split_missing_required_rows(work, required_cols)
    if not rej_missing.empty:
        rejected_parts.append(rej_missing)

    # Bước 4: Tách các dòng sai kiểu số (ví dụ chữ 'twenty' nằm trong cột số)
    work, rej_num = split_invalid_numeric_rows(work, numeric_cols, required_cols=set(required_cols))
    if not rej_num.empty:
        rejected_parts.append(rej_num)

    # Bước 5: Khử trùng lặp theo khóa nghiệp vụ của từng nguồn
    work, dup_removed = deduplicate_by_business_key(work, dedup_key_cols, order_by_col=order_by_col)

    rejected_df = pd.concat(rejected_parts, ignore_index=True) if rejected_parts else pd.DataFrame()
    rows_cleaned = len(work)
    rows_rejected = len(rejected_df)

    # Kiểm tra phương trình đối soát bắt buộc của Task 4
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
