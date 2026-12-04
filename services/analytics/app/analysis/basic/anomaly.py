from __future__ import annotations

import math
from typing import Any, Literal

import polars as pl

from app.charts.builder import build_chart_payload
from app.contracts.models import ChartOptions, ColumnSemanticType, ColumnSubType

AnomalyMethodReq = Literal["auto", "mad_zscore", "iqr", "rolling_zscore"]
ExecutedAnomaly = Literal["mad_zscore", "iqr", "rolling_zscore"]


def _clean_num(val: Any, digits: int = 4) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def run_detect_anomaly(
    df: pl.DataFrame,
    *,
    value_column: str,
    time_column: str | None = None,
    label_columns: list[str] | None = None,
    method: AnomalyMethodReq = "auto",
    sensitivity: float | None = None,
    max_anomalies: int = 25,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> dict[str, Any]:
    if value_column not in df.columns:
        raise ValueError(f"Value column '{value_column}' not found in dataset")
    if time_column and time_column not in df.columns:
        raise ValueError(f"Time column '{time_column}' not found in dataset")

    types_map = column_types or {}
    sub_map = column_sub_types or {}
    total_rows = df.height
    caveats: list[str] = []

    ctx_cols = [
        c
        for c in (label_columns or [])
        if c in df.columns and c not in (value_column, time_column)
    ][:5]
    if not ctx_cols:
        # Pick up to 3 informative context columns automatically
        for c in df.columns:
            if c in (value_column, time_column):
                continue
            c_type = types_map.get(c)
            if c_type in ("id", "categorical", "ordinal") or df[c].dtype == pl.Utf8:
                ctx_cols.append(c)
                if len(ctx_cols) >= 3:
                    break

    work = df.with_row_index("_row_idx").with_columns(
        pl.col(value_column).cast(pl.Float64, strict=False).alias("_val")
    )
    work = work.filter(pl.col("_val").is_not_null() & pl.col("_val").is_finite())
    n = work.height
    if n < 5:
        raise ValueError(
            f"Cần ít nhất 5 quan sát số hợp lệ ở '{value_column}' để phát hiện bất thường (hiện có {n})."
        )

    missing_rows = total_rows - n
    if missing_rows > 0:
        caveats.append(f"Bỏ qua {missing_rows} dòng thiếu giá trị hợp lệ ở '{value_column}'.")

    selected_method: ExecutedAnomaly
    selection_reason: str

    if method == "auto":
        if time_column and n >= 20:
            selected_method = "rolling_zscore"
            selection_reason = (
                f"Tự động chọn Rolling Z-Score theo cột thời gian '{time_column}' để bắt đột biến cục bộ."
            )
        else:
            selected_method = "mad_zscore"
            selection_reason = (
                "Tự động chọn Modified Z-Score dựa trên trung vị & MAD để kháng hiện tượng che khuất (masking)."
            )
    else:
        if method == "rolling_zscore" and not time_column:
            caveats.append(
                "Phương pháp 'rolling_zscore' không có timeColumn nên tính cửa sổ trượt theo thứ tự dòng hiện tại."
            )
        selected_method = method
        selection_reason = f"Người dùng chỉ định phương pháp '{selected_method}'."

    median_val = float(work["_val"].median() or 0.0)
    std_val = float(work["_val"].std(ddof=1) or 0.0)
    q1 = float(work["_val"].quantile(0.25) or median_val)
    q3 = float(work["_val"].quantile(0.75) or median_val)
    iqr = max(0.0, q3 - q1)
    mad = float((work["_val"] - median_val).abs().median() or 0.0)

    lower_bound: float | None = None
    upper_bound: float | None = None
    threshold: float
    baseline_center: float
    baseline_scale: float

    if selected_method == "iqr":
        threshold = float(sensitivity) if sensitivity and sensitivity > 0 else 1.5
        baseline_center = median_val
        baseline_scale = iqr
        lower_bound = q1 - threshold * iqr
        upper_bound = q3 + threshold * iqr
        denom = iqr if iqr > 0 else (std_val if std_val > 0 else 1.0)
        scored = work.with_columns(
            pl.when(pl.col("_val") > upper_bound)
            .then((pl.col("_val") - q3) / denom)
            .when(pl.col("_val") < lower_bound)
            .then((q1 - pl.col("_val")) / denom)
            .otherwise(0.0)
            .alias("_score"),
            pl.when(pl.col("_val") > upper_bound)
            .then(pl.lit("high"))
            .otherwise(pl.lit("low"))
            .alias("_dir"),
            ((pl.col("_val") > upper_bound) | (pl.col("_val") < lower_bound)).alias("_is_anom"),
        )
        if iqr == 0:
            caveats.append(
                f"IQR = 0 (hơn 50% dữ liệu trùng giá trị {median_val}); mọi giá trị khác phân vị giữa đều vượt ngưỡng Tukey."
            )

    elif selected_method == "mad_zscore":
        threshold = float(sensitivity) if sensitivity and sensitivity > 0 else 3.5
        baseline_center = median_val
        if mad > 0:
            scale = mad / 0.67448975
            baseline_scale = mad
        else:
            caveats.append(
                "MAD = 0 do nhiều giá trị trùng lặp; tự động chuyển sang độ lệch chuẩn (std) để tính điểm Z."
            )
            scale = std_val
            baseline_scale = std_val

        if scale <= 0:
            scored = work.with_columns(
                pl.lit(0.0).alias("_score"),
                pl.lit("high").alias("_dir"),
                pl.lit(False).alias("_is_anom"),
            )
            lower_bound = median_val
            upper_bound = median_val
        else:
            lower_bound = median_val - threshold * scale
            upper_bound = median_val + threshold * scale
            scored = work.with_columns(
                ((pl.col("_val") - median_val).abs() / scale).alias("_score"),
                pl.when(pl.col("_val") >= median_val)
                .then(pl.lit("high"))
                .otherwise(pl.lit("low"))
                .alias("_dir"),
            ).with_columns((pl.col("_score") > threshold).alias("_is_anom"))

    else:
        # rolling_zscore
        threshold = float(sensitivity) if sensitivity and sensitivity > 0 else 3.0
        if time_column:
            work = work.sort(time_column)
        win = max(5, min(20, n // 5))
        baseline_center = median_val
        baseline_scale = std_val
        global_fallback_sd = std_val if std_val > 0 else 1.0

        scored = (
            work.with_columns(
                pl.col("_val")
                .rolling_median(window_size=win, min_samples=3)
                .alias("_roll_med"),
                pl.col("_val")
                .rolling_std(window_size=win, min_samples=3)
                .alias("_roll_sd"),
            )
            .with_columns(
                pl.when(
                    pl.col("_roll_sd").is_null()
                    | (~pl.col("_roll_sd").is_finite())
                    | (pl.col("_roll_sd") <= 1e-12)
                )
                .then(pl.lit(global_fallback_sd))
                .otherwise(pl.col("_roll_sd"))
                .alias("_eff_sd"),
                pl.col("_roll_med").fill_null(median_val).alias("_eff_med"),
            )
            .with_columns(
                ((pl.col("_val") - pl.col("_eff_med")).abs() / pl.col("_eff_sd")).alias(
                    "_score"
                ),
                pl.when(pl.col("_val") >= pl.col("_eff_med"))
                .then(pl.lit("high"))
                .otherwise(pl.lit("low"))
                .alias("_dir"),
            )
            .with_columns((pl.col("_score") > threshold).alias("_is_anom"))
        )
        caveats.append(f"Cửa sổ trượt (rolling window) kích thước w = {win} quan sát.")

    anom_df = scored.filter(pl.col("_is_anom")).sort("_score", descending=True)
    anom_count = anom_df.height
    anom_ratio = round(anom_count / max(1, n), 4)

    top_limit = max(1, min(100, max_anomalies))
    anomalies_list: list[dict[str, Any]] = []
    for row in anom_df.head(top_limit).to_dicts():
        ctx_dict: dict[str, str | float | int | bool | None] = {}
        for c in ctx_cols:
            raw_v = row.get(c)
            if raw_v is None or isinstance(raw_v, (str, int, float, bool)):
                ctx_dict[c] = raw_v
            else:
                ctx_dict[c] = str(raw_v)

        ts_val = str(row[time_column]) if time_column and row.get(time_column) is not None else None
        anomalies_list.append(
            {
                "rowIndex": int(row["_row_idx"]),
                "value": _clean_num(row["_val"], 4),
                "score": _clean_num(row["_score"], 3),
                "direction": "high" if row["_dir"] == "high" else "low",
                "timestamp": ts_val,
                "context": ctx_dict,
            }
        )

    if anom_count > top_limit:
        caveats.append(
            f"Hiển thị Top {top_limit} điểm lệch mạnh nhất trên tổng số {anom_count} điểm vượt ngưỡng."
        )

    # Build visual chart payload
    if time_column:
        chart_payload = build_chart_payload(
            df,
            kind="timeseries",
            columns=[time_column, value_column],
            column_types=types_map,
            column_sub_types=sub_map,
            options=ChartOptions(),
        )
    else:
        chart_payload = build_chart_payload(
            df,
            kind="boxplot",
            columns=[value_column],
            column_types=types_map,
            column_sub_types=sub_map,
            options=ChartOptions(),
        )

    if anom_count == 0:
        summary = (
            f"Không phát hiện điểm bất thường nào trên cột '{value_column}' "
            f"(n = {n}, phương pháp {selected_method}, ngưỡng = {threshold})."
        )
    else:
        top_first = anomalies_list[0]
        summary = (
            f"Phát hiện {anom_count} điểm bất thường ({round(anom_ratio * 100, 2)}%) ở cột '{value_column}' "
            f"bằng {selected_method} (ngưỡng = {threshold}). "
            f"Điểm lệch lớn nhất tại dòng #{top_first['rowIndex']}: giá trị = {top_first['value']} (score = {top_first['score']})."
        )

    return {
        "summary": summary,
        "result": {
            "valueColumn": value_column,
            "timeColumn": time_column,
            "selectedMethod": selected_method,
            "selectionReason": selection_reason,
            "threshold": _clean_num(threshold, 3),
            "bounds": {
                "lower": _clean_num(lower_bound, 4) if lower_bound is not None else None,
                "upper": _clean_num(upper_bound, 4) if upper_bound is not None else None,
            },
            "baselineCenter": _clean_num(baseline_center, 4),
            "baselineScale": _clean_num(baseline_scale, 4),
            "totalEvaluated": n,
            "anomalyCount": anom_count,
            "anomalyRatio": anom_ratio,
            "anomalies": anomalies_list,
        },
        "chart": chart_payload.model_dump(),
        "rowsTotal": total_rows,
        "rowsUsed": n,
        "method": selected_method,
        "caveats": caveats,
    }
