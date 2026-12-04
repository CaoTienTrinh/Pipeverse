from __future__ import annotations

import math
from typing import Any, Literal

import polars as pl

from app.analysis.basic.distributions import (
    benjamini_hochberg_fdr,
    student_t_two_tailed_p,
)
from app.charts.builder import build_chart_payload
from app.contracts.models import ChartOptions, ColumnSemanticType, ColumnSubType
from app.typing.detector import detect_column_semantics

MethodRequest = Literal["auto", "pearson", "spearman"]
Magnitude = Literal["negligible", "small", "medium", "large"]


def _clean_num(val: Any, digits: int = 6) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def _classify_corr(r_abs: float) -> Magnitude:
    if r_abs < 0.1:
        return "negligible"
    if r_abs < 0.3:
        return "small"
    if r_abs < 0.5:
        return "medium"
    return "large"


def _corr_p_value(r: float, n: int) -> float:
    if n < 3 or not math.isfinite(r):
        return 1.0
    if abs(r) >= 0.9999999999:
        return 0.0
    df = float(n - 2)
    t_stat = r * math.sqrt(df / max(1e-15, 1.0 - r * r))
    return student_t_two_tailed_p(t_stat, df)


def _fisher_ci_95(r: float, n: int) -> tuple[float | None, float | None]:
    if n < 4 or not math.isfinite(r):
        return None, None
    r_clamped = max(-0.999999, min(0.999999, r))
    z = 0.5 * math.log((1.0 + r_clamped) / (1.0 - r_clamped))
    se = 1.0 / math.sqrt(n - 3)
    z_low = z - 1.959963984540054 * se
    z_high = z + 1.959963984540054 * se
    return round(math.tanh(z_low), 4), round(math.tanh(z_high), 4)


def _compute_pair(
    df: pl.DataFrame,
    x_col: str,
    y_col: str,
    primary_method: Literal["pearson", "spearman"],
    alpha: float,
) -> dict[str, Any] | None:
    sub = (
        df.select(
            pl.col(x_col).cast(pl.Float64, strict=False).alias("_x"),
            pl.col(y_col).cast(pl.Float64, strict=False).alias("_y"),
        )
        .filter(
            pl.col("_x").is_not_null()
            & pl.col("_x").is_finite()
            & pl.col("_y").is_not_null()
            & pl.col("_y").is_finite()
        )
    )
    n = sub.height
    if n < 3:
        return None

    stats_df = sub.select(
        pl.corr("_x", "_y", method="pearson").alias("pearson_r"),
        pl.corr(
            pl.col("_x").rank(method="average"),
            pl.col("_y").rank(method="average"),
            method="pearson",
        ).alias("spearman_rho"),
    )
    row = stats_df.to_dicts()[0]
    r_raw = row["pearson_r"]
    rho_raw = row["spearman_rho"]
    r = float(r_raw) if r_raw is not None and math.isfinite(float(r_raw)) else 0.0
    rho = float(rho_raw) if rho_raw is not None and math.isfinite(float(rho_raw)) else 0.0

    p_pearson = _corr_p_value(r, n)
    p_spearman = _corr_p_value(rho, n)
    ci_low, ci_high = _fisher_ci_95(r, n)

    primary_coef = r if primary_method == "pearson" else rho
    primary_p = p_pearson if primary_method == "pearson" else p_spearman

    return {
        "xColumn": x_col,
        "yColumn": y_col,
        "n": n,
        "pearsonR": _clean_num(r, 4),
        "pearsonPValue": _clean_num(p_pearson, 6),
        "ci95Low": ci_low,
        "ci95High": ci_high,
        "rSquared": _clean_num(r * r, 4),
        "spearmanRho": _clean_num(rho, 4),
        "spearmanPValue": _clean_num(p_spearman, 6),
        "primaryMethod": primary_method,
        "primaryCoefficient": _clean_num(primary_coef, 4),
        "primaryPValue": _clean_num(primary_p, 6),
        "fdrQValue": None,
        "significant": bool(primary_p < alpha),
        "strength": _classify_corr(abs(primary_coef)),
    }


def run_correlate(
    df: pl.DataFrame,
    *,
    x_column: str | None = None,
    y_column: str | None = None,
    columns: list[str] | None = None,
    method: MethodRequest = "auto",
    alpha: float = 0.05,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> dict[str, Any]:
    types_map = column_types or {}
    sub_map = column_sub_types or {}
    total_rows = df.height
    caveats: list[str] = []

    if x_column and y_column:
        if x_column not in df.columns or y_column not in df.columns:
            raise ValueError(f"Columns '{x_column}' or '{y_column}' not found in dataset")
        if x_column == y_column:
            raise ValueError("xColumn and yColumn must be different columns")

        x_type = types_map.get(x_column) or detect_column_semantics(df[x_column])[0]
        y_type = types_map.get(y_column) or detect_column_semantics(df[y_column])[0]

        if method == "auto":
            if x_type == "ordinal" or y_type == "ordinal":
                chosen_method: Literal["pearson", "spearman"] = "spearman"
                caveats.append(
                    "Tự động ưu tiên Spearman ρ do có ít nhất một biến thứ tự (ordinal/Likert)."
                )
            else:
                chosen_method = "pearson"
        else:
            chosen_method = method

        pair = _compute_pair(df, x_column, y_column, chosen_method, alpha)
        if pair is None:
            raise ValueError(
                f"Không đủ cặp quan sát số hợp lệ giữa '{x_column}' và '{y_column}' (cần n ≥ 3)."
            )

        if pair["n"] < 20:
            caveats.append(
                f"Cỡ mẫu cặp quan sát nhỏ (n = {pair['n']} < 20); khoảng tin cậy hệ số tương quan khá rộng."
            )
        if abs(pair["pearsonR"] - pair["spearmanRho"]) > 0.22:
            caveats.append(
                f"Chênh lệch đáng kể giữa Pearson r ({pair['pearsonR']}) và Spearman ρ ({pair['spearmanRho']}): "
                "có thể tồn tại điểm ngoại lai (outliers) hoặc quan hệ phi tuyến đơn điệu."
            )

        chart_payload = build_chart_payload(
            df,
            kind="scatter",
            columns=[x_column, y_column],
            column_types=types_map,
            column_sub_types=sub_map,
            options=ChartOptions(),
        )

        coef_label = "r" if chosen_method == "pearson" else "ρ"
        sig_text = (
            f"có ý nghĩa thống kê (p = {pair['primaryPValue']:.4g} < α={alpha})"
            if pair["significant"]
            else f"không có ý nghĩa thống kê (p = {pair['primaryPValue']:.4g} ≥ α={alpha})"
        )
        summary = (
            f"Tương quan giữa '{x_column}' và '{y_column}': {chosen_method.capitalize()} "
            f"{coef_label} = {pair['primaryCoefficient']} [{pair['strength']}], {sig_text} trên n = {pair['n']} dòng."
        )

        return {
            "summary": summary,
            "result": {
                "mode": "pair",
                "methodUsed": chosen_method,
                "alpha": alpha,
                "columnsEvaluated": [x_column, y_column],
                "pairs": [pair],
            },
            "chart": chart_payload.model_dump(),
            "rowsTotal": total_rows,
            "rowsUsed": pair["n"],
            "method": f"{chosen_method}_correlation",
            "caveats": caveats,
        }

    # Matrix mode
    candidate_cols: list[str] = []
    if columns:
        for c in columns:
            if c not in df.columns:
                raise ValueError(f"Column '{c}' not found in dataset")
            candidate_cols.append(c)
    else:
        for c in df.columns:
            c_type = types_map.get(c) or detect_column_semantics(df[c])[0]
            if c_type in ("numeric", "ordinal") and df[c].dtype.is_numeric():
                candidate_cols.append(c)

    if len(candidate_cols) < 2:
        raise ValueError("Cần ít nhất 2 cột số (numeric/ordinal) để phân tích ma trận tương quan.")
    if len(candidate_cols) > 15:
        caveats.append(
            f"Giới hạn 15 cột số đầu tiên (trên tổng {len(candidate_cols)} cột) để kiểm soát bội kiểm định."
        )
        candidate_cols = candidate_cols[:15]

    has_ordinal = any(
        (types_map.get(c) or detect_column_semantics(df[c])[0]) == "ordinal"
        for c in candidate_cols
    )
    chosen_method = (
        ("spearman" if has_ordinal else "pearson") if method == "auto" else method
    )

    pairs: list[dict[str, Any]] = []
    for i in range(len(candidate_cols)):
        for j in range(i + 1, len(candidate_cols)):
            p_item = _compute_pair(
                df, candidate_cols[i], candidate_cols[j], chosen_method, alpha
            )
            if p_item is not None:
                pairs.append(p_item)

    if not pairs:
        raise ValueError("Không tính được cặp tương quan hợp lệ nào (quá nhiều giá trị thiếu hoặc hằng số).")

    # Apply Benjamini-Hochberg FDR across all tested pairs
    raw_ps = [float(p["primaryPValue"]) for p in pairs]
    q_vals = benjamini_hochberg_fdr(raw_ps)
    for item, q_val in zip(pairs, q_vals, strict=True):
        item["fdrQValue"] = _clean_num(q_val, 6)
        if len(pairs) > 3:
            item["significant"] = bool(q_val < alpha)

    if len(pairs) > 3:
        caveats.append(
            f"Đã áp dụng hiệu chỉnh đa kiểm định Benjamini-Hochberg FDR (q-value < {alpha}) cho {len(pairs)} cặp biến."
        )

    pairs.sort(key=lambda item: abs(float(item["primaryCoefficient"])), reverse=True)
    sig_pairs = [p for p in pairs if p["significant"]]

    chart_payload = build_chart_payload(
        df,
        kind="heatmap",
        columns=candidate_cols,
        column_types=types_map,
        column_sub_types=sub_map,
        options=ChartOptions(),
    )

    top = pairs[0]
    summary = (
        f"Đã quét {len(pairs)} cặp trên {len(candidate_cols)} cột ({chosen_method}): "
        f"phát hiện {len(sig_pairs)} cặp có ý nghĩa thống kê. "
        f"Mạnh nhất: '{top['xColumn']}' × '{top['yColumn']}' "
        f"({top['primaryCoefficient']}, p = {top['primaryPValue']:.4g})."
    )

    return {
        "summary": summary,
        "result": {
            "mode": "matrix",
            "methodUsed": chosen_method,
            "alpha": alpha,
            "columnsEvaluated": candidate_cols,
            "pairs": pairs,
        },
        "chart": chart_payload.model_dump(),
        "rowsTotal": total_rows,
        "rowsUsed": chart_payload.meta.rowsUsed,
        "method": f"{chosen_method}_correlation_fdr",
        "caveats": caveats,
    }
