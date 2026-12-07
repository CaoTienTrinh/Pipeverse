# Mục đích: Kiểm tra bảng sau biến đổi có đầy đủ các trường theo đặc tả trong `configs/schemas/*.yaml`.

from __future__ import annotations

from typing import Any

import pandas as pd


def check_target_schema(df: pd.DataFrame, schema_cfg: dict[str, Any]) -> tuple[bool, list[str]]:
    expected = list((schema_cfg.get("target_columns") or {}).keys())
    missing = [c for c in expected if c not in df.columns]
    return len(missing) == 0, missing
