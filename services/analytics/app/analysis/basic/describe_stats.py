from __future__ import annotations

import math
from typing import Any

import polars as pl

from app.analysis.basic.distributions import student_t_critical_95
from app.contracts.models import ColumnSemanticType, ColumnSubType
from app.typing.detector import detect_column_semantics


def _clean_num(val: Any, digits: int = 4) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def run_describe_stats(
    df: pl.DataFrame,
    *,
    columns: list[str] | None = None,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> dict[str, Any]:
    types_map = column_types or {}
    sub_map = column_sub_types or {}
    rows_total = df.height
    target_cols = [c for c in (columns or df.columns) if c in df.columns][:30]
    if not target_cols:
        raise ValueError("Không tìm thấy cột hợp lệ để thống kê mô tả.")

    details: list[dict[str, Any]] = []
    caveats: list[str] = []

    for col_name in target_cols:
        s = df[col_name]
        sem_detected, sub_detected, _ = detect_column_semantics(s)
        sem_type = types_map.get(col_name, sem_detected)
        sub_type = sub_map.get(col_name, sub_detected)

        missing_count = int(s.null_count())
        n_valid = rows_total - missing_count
        missing_ratio = round(missing_count / max(1, rows_total), 4)
        unique_count = int(s.drop_nulls().n_unique()) if n_valid > 0 else 0

        if missing_ratio > 0.2:
            caveats.append(
                f"Cột '{col_name}' thiếu {round(missing_ratio * 100, 1)}% dữ liệu; thống kê mô tả có thể chịu thiên lệch chọn mẫu."
            )

        numeric_block: dict[str, Any] | None = None
        cat_block: dict[str, Any] | None = None

        if sem_type == "numeric" or (sem_type == "ordinal" and s.dtype.is_numeric()):
            nums = s.cast(pl.Float64, strict=False).drop_nulls()
            nums = nums.filter(nums.is_finite())
            n_num = nums.len()
            if n_num > 0:
                mean_v = float(nums.mean() or 0.0)
                std_v = float(nums.std(ddof=1) or 0.0) if n_num > 1 else 0.0
                se_v = std_v / math.sqrt(n_num) if n_num > 1 else 0.0
                t_crit = student_t_critical_95(max(1.0, float(n_num - 1))) if n_num > 1 else 0.0
                ci_low = mean_v - t_crit * se_v
                ci_high = mean_v + t_crit * se_v
                p25 = float(nums.quantile(0.25) or mean_v)
                p50 = float(nums.median() or mean_v)
                p75 = float(nums.quantile(0.75) or mean_v)
                iqr = max(0.0, p75 - p25)
                cv = (std_v / abs(mean_v)) if abs(mean_v) > 1e-9 else None
                skew_v = float(nums.skew(bias=False) or 0.0) if n_num > 2 else 0.0
                kurt_v = float(nums.kurtosis(fisher=True, bias=False) or 0.0) if n_num > 3 else 0.0

                numeric_block = {
                    "mean": _clean_num(mean_v),
                    "std": _clean_num(std_v),
                    "se": _clean_num(se_v),
                    "ci95Low": _clean_num(ci_low),
                    "ci95High": _clean_num(ci_high),
                    "min": _clean_num(nums.min()),
                    "p05": _clean_num(nums.quantile(0.05)),
                    "p25": _clean_num(p25),
                    "median": _clean_num(p50),
                    "p75": _clean_num(p75),
                    "p95": _clean_num(nums.quantile(0.95)),
                    "max": _clean_num(nums.max()),
                    "iqr": _clean_num(iqr),
                    "cv": _clean_num(cv) if cv is not None else None,
                    "skew": _clean_num(skew_v),
                    "kurtosis": _clean_num(kurt_v),
                }
        elif sem_type in ("categorical", "ordinal", "boolean", "geo"):
            strs = s.drop_nulls().cast(pl.Utf8, strict=False)
            n_cat = strs.len()
            if n_cat > 0:
                vc = strs.value_counts(sort=True)
                top_vals: list[dict[str, Any]] = []
                entropy = 0.0
                counts_col = vc["count"].to_list()
                vals_col = vc[col_name].to_list()
                for val_item, cnt in zip(vals_col, counts_col, strict=True):
                    p = float(cnt) / n_cat
                    if p > 0:
                        entropy -= p * math.log2(p)
                    if len(top_vals) < 6:
                        top_vals.append(
                            {
                                "value": str(val_item),
                                "count": int(cnt),
                                "ratio": round(p, 4),
                            }
                        )
                dom_ratio = round(float(counts_col[0]) / n_cat, 4) if counts_col else 0.0
                cat_block = {
                    "topValues": top_vals,
                    "entropy": _clean_num(entropy, 3),
                    "dominanceRatio": dom_ratio,
                }

        details.append(
            {
                "name": col_name,
                "type": sem_type,
                "subType": sub_type,
                "nValid": n_valid,
                "missingCount": missing_count,
                "missingRatio": missing_ratio,
                "uniqueCount": unique_count,
                "numeric": numeric_block,
                "categorical": cat_block,
            }
        )

    num_count = sum(1 for d in details if d["numeric"] is not None)
    cat_count = sum(1 for d in details if d["categorical"] is not None)
    summary = (
        f"Đã tổng hợp thống kê mô tả cho {len(details)} cột trên {rows_total} dòng "
        f"({num_count} cột định lượng kèm khoảng tin cậy 95%, {cat_count} cột phân loại kèm entropy)."
    )

    return {
        "summary": summary,
        "result": {
            "rowsTotal": rows_total,
            "columns": details,
        },
        "chart": None,
        "rowsTotal": rows_total,
        "rowsUsed": rows_total,
        "method": "descriptive_moments_and_entropy",
        "caveats": caveats,
    }
