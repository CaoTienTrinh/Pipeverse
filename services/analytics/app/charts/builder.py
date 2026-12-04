from __future__ import annotations

import datetime as dt
import math
from statistics import NormalDist
from typing import Any, Literal

import polars as pl

from app.contracts.models import (
    ChartColumnInfo,
    ChartHints,
    ChartKindRequest,
    ChartMeta,
    ChartOptions,
    ChartPayloadModel,
    ChartType,
    ColumnSemanticType,
    ColumnSubType,
)
from app.typing.detector import detect_column_semantics

_STD_NORMAL = NormalDist(0.0, 1.0)

_LIKERT_SCORE_KEYWORDS: list[tuple[str, int]] = [
    ("rất không đồng ý", 1),
    ("hoàn toàn không đồng ý", 1),
    ("strongly disagree", 1),
    ("rất không hài lòng", 1),
    ("very dissatisfied", 1),
    ("rất tệ", 1),
    ("rất kém", 1),
    ("rất thấp", 1),
    ("chưa hài lòng", 2),
    ("không hài lòng", 2),
    ("không thích", 2),
    ("không đồng ý", 2),
    ("dissatisfied", 2),
    ("unhappy", 2),
    ("disagree", 2),
    ("kém", 2),
    ("thấp", 2),
    ("low", 2),
    ("poor", 2),
    ("trung lập", 3),
    ("bình thường", 3),
    ("phân vân", 3),
    ("vừa", 3),
    ("trung bình", 3),
    ("neutral", 3),
    ("medium", 3),
    ("rất đồng ý", 5),
    ("hoàn toàn đồng ý", 5),
    ("strongly agree", 5),
    ("rất hài lòng", 5),
    ("xuất sắc", 5),
    ("rất tốt", 5),
    ("rất cao", 5),
    ("very high", 5),
    ("đồng ý", 4),
    ("hài lòng", 4),
    ("agree", 4),
    ("tốt", 4),
    ("cao", 4),
    ("high", 4),
    ("good", 4),
]


def _num(val: Any, digits: int = 4) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def _resolve_semantics(
    df: pl.DataFrame,
    col_name: str,
    overrides: dict[str, ColumnSemanticType],
    sub_overrides: dict[str, ColumnSubType],
) -> tuple[ColumnSemanticType, ColumnSubType | None, str | None]:
    sem_type, sem_sub, sem_unit = detect_column_semantics(df[col_name])
    kind = overrides.get(col_name, sem_type)
    sub = sub_overrides.get(col_name, sem_sub)
    return kind, sub, sem_unit


def _recommend_chart_type(
    df: pl.DataFrame,
    col_infos: list[ChartColumnInfo],
    sub_types: dict[str, ColumnSubType | None],
    all_overrides: dict[str, ColumnSemanticType],
) -> ChartType:
    if len(col_infos) == 0:
        num_count = sum(
            1
            for c in df.columns
            if _resolve_semantics(df, c, all_overrides, {})[0] == "numeric"
        )
        return "heatmap" if num_count >= 2 else "missing_matrix"

    if len(col_infos) == 1:
        c = col_infos[0]
        if c.kind == "numeric":
            return "histogram"
        if c.kind == "datetime":
            return "timeseries"
        if c.kind == "boolean":
            return "donut"
        if c.kind == "ordinal" and sub_types.get(c.name) == "likert":
            return "likert"
        return "bar"

    if len(col_infos) == 2:
        c1, c2 = col_infos[0], col_infos[1]
        kinds = {c1.kind, c2.kind}
        if c1.kind == "numeric" and c2.kind == "numeric":
            return "scatter"
        if "datetime" in kinds:
            return "timeseries"
        if "numeric" in kinds:
            return "boxplot"
        return "heatmap"

    num_cols = [c for c in col_infos if c.kind == "numeric"]
    if len(num_cols) >= 2:
        return "scatter"
    if len(num_cols) == 1:
        return "treemap"
    return "heatmap"


def _build_histogram(
    df: pl.DataFrame,
    col: ChartColumnInfo,
    options: ChartOptions,
) -> ChartPayloadModel:
    total = df.height
    s = df[col.name].cast(pl.Float64, strict=False)
    valid = s.drop_nulls().filter(s.drop_nulls().is_finite())
    n = valid.len()
    missing = total - n

    if n == 0:
        return ChartPayloadModel(
            type="histogram",
            title=f"Phân phối {col.name}",
            columns=[col],
            data={"bins": []},
            stats={
                "count": 0,
                "missing": missing,
                "min": 0,
                "max": 0,
                "mean": 0,
                "median": 0,
                "std": 0,
                "p05": 0,
                "p95": 0,
                "skew": 0,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    lo = float(valid.min())  # type: ignore[arg-type]
    hi = float(valid.max())  # type: ignore[arg-type]
    mean_v = _num(valid.mean())
    median_v = _num(valid.median())
    std_v = _num(valid.std())
    p05 = _num(valid.quantile(0.05))
    p95 = _num(valid.quantile(0.95))
    q25 = _num(valid.quantile(0.25))
    q75 = _num(valid.quantile(0.75))
    skew_raw = valid.skew() if n >= 3 else 0.0
    skew_v = _num(skew_raw)

    if lo == hi:
        bins_data = [{"x0": _num(lo - 0.5), "x1": _num(hi + 0.5), "count": int(n)}]
    else:
        if isinstance(options.bins, int) and 2 <= options.bins <= 80:
            n_bins = options.bins
        else:
            iqr = q75 - q25
            if iqr > 0:
                bw = 2.0 * iqr / (n ** (1.0 / 3.0))
                n_bins = max(5, min(80, math.ceil((hi - lo) / bw))) if bw > 0 else 20
            else:
                n_bins = max(5, min(40, math.ceil(math.sqrt(n))))

        step = (hi - lo) / n_bins
        counts = [0] * n_bins
        for v in valid.to_list():
            if v is None:
                continue
            idx = int((float(v) - lo) / step)
            if idx >= n_bins:
                idx = n_bins - 1
            elif idx < 0:
                idx = 0
            counts[idx] += 1

        bins_data = [
            {
                "x0": _num(lo + i * step),
                "x1": _num(lo + (i + 1) * step if i < n_bins - 1 else hi),
                "count": counts[i],
            }
            for i in range(n_bins)
        ]

    hints = (
        ChartHints(scale="log", reason="skew > 2")
        if abs(skew_v) > 2.0 and n >= 5
        else None
    )

    return ChartPayloadModel(
        type="histogram",
        title=f"Phân phối {col.name}",
        subtitle=f"Trung vị: {median_v:g} • Trung bình: {mean_v:g}",
        columns=[col],
        data={"bins": bins_data},
        stats={
            "count": int(n),
            "missing": int(missing),
            "min": _num(lo),
            "max": _num(hi),
            "mean": mean_v,
            "median": median_v,
            "std": std_v,
            "p05": p05,
            "p95": p95,
            "skew": skew_v,
        },
        meta=ChartMeta(rowsUsed=int(n), sampled=False),
        hints=hints,
    )


def _compute_box_group(group_label: str, s: pl.Series) -> dict[str, Any] | None:
    valid = s.drop_nulls().filter(s.drop_nulls().is_finite())
    n = valid.len()
    if n == 0:
        return None
    q1 = float(valid.quantile(0.25))  # type: ignore[arg-type]
    med = float(valid.quantile(0.50))  # type: ignore[arg-type]
    q3 = float(valid.quantile(0.75))  # type: ignore[arg-type]
    iqr = q3 - q1
    fence_low = q1 - 1.5 * iqr
    fence_high = q3 + 1.5 * iqr

    inliers = valid.filter((valid >= fence_low) & (valid <= fence_high))
    whisker_low = float(inliers.min()) if inliers.len() > 0 else q1  # type: ignore[arg-type]
    whisker_high = float(inliers.max()) if inliers.len() > 0 else q3  # type: ignore[arg-type]

    outlier_series = valid.filter((valid < fence_low) | (valid > fence_high))
    total_outliers = int(outlier_series.len())
    outliers_sample = [
        _num(v) for v in outlier_series.head(200).to_list() if v is not None
    ]

    return {
        "group": group_label,
        "count": int(n),
        "q1": _num(q1),
        "median": _num(med),
        "q3": _num(q3),
        "whiskerLow": _num(whisker_low),
        "whiskerHigh": _num(whisker_high),
        "outliers": outliers_sample,
        "totalOutliers": total_outliers,
    }


def _build_boxplot(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    num_col = next((c for c in cols if c.kind == "numeric"), cols[0])
    grp_col = next((c for c in cols if c.name != num_col.name), None)

    total = df.height
    groups_data: list[dict[str, Any]] = []
    rows_used = 0

    if grp_col is None:
        s = df[num_col.name].cast(pl.Float64, strict=False)
        box = _compute_box_group(num_col.name, s)
        if box:
            groups_data.append(box)
            rows_used = box["count"]
        title = f"Boxplot {num_col.name}"
    else:
        sub = df.select(
            [
                pl.col(grp_col.name).cast(pl.Utf8).fill_null("(Thiếu)").alias("_grp"),
                pl.col(num_col.name).cast(pl.Float64, strict=False).alias("_val"),
            ]
        ).drop_nulls(["_val"])
        top_groups = (
            sub.group_by("_grp")
            .len()
            .sort("len", descending=True)
            .head(options.topN)["_grp"]
            .to_list()
        )
        for g_name in top_groups:
            g_series = sub.filter(pl.col("_grp") == g_name)["_val"]
            box = _compute_box_group(str(g_name), g_series)
            if box:
                groups_data.append(box)
                rows_used += box["count"]
        title = f"Boxplot {num_col.name} theo {grp_col.name}"

    return ChartPayloadModel(
        type="boxplot",
        title=title,
        columns=cols,
        data={"groups": groups_data},
        stats={
            "count": rows_used,
            "missing": max(0, total - rows_used),
            "groupCount": len(groups_data),
        },
        meta=ChartMeta(rowsUsed=rows_used, sampled=False),
    )


def _build_bar(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    num_cols = [c for c in cols if c.kind == "numeric"]
    cat_cols = [c for c in cols if c.kind != "numeric"]
    col = cat_cols[0] if cat_cols else cols[0]
    weight_col = num_cols[0] if num_cols and cat_cols else None

    total = df.height
    if weight_col is not None:
        work = (
            df.select(
                [
                    pl.col(col.name).cast(pl.Utf8).alias("_k"),
                    pl.col(weight_col.name).cast(pl.Float64, strict=False).alias("_w"),
                ]
            )
            .drop_nulls(["_k", "_w"])
            .filter(pl.col("_w").is_finite() & (pl.col("_w") >= 0))
        )
        n = work.height
        missing = total - n
        if n == 0:
            return ChartPayloadModel(
                type="bar",
                title=f"Tổng {weight_col.name} theo {col.name}",
                columns=cols,
                data={"items": []},
                stats={"count": 0, "missing": missing, "unique": 0},
                meta=ChartMeta(rowsUsed=0, sampled=False),
            )

        agg = (
            work.group_by("_k")
            .agg(pl.col("_w").sum().alias("val"))
            .sort("val", descending=True)
        )
        unique_total = agg.height
        grand_total = float(agg["val"].sum() or 0.0)
        denom = grand_total if grand_total > 0 else 1.0
        top_df = agg.head(options.topN)

        items: list[dict[str, Any]] = []
        top_sum = 0.0
        for row in top_df.select(["_k", "val"]).iter_rows():
            val_f = float(row[1])
            top_sum += val_f
            items.append(
                {
                    "label": str(row[0]),
                    "count": _num(val_f),
                    "ratio": round(val_f / denom, 4),
                    "isOther": False,
                }
            )

        other_val = grand_total - top_sum
        if other_val > 1e-6 and unique_total > options.topN:
            items.append(
                {
                    "label": f"Khác ({unique_total - options.topN} nhóm)",
                    "count": _num(other_val),
                    "ratio": round(other_val / denom, 4),
                    "isOther": True,
                }
            )

        return ChartPayloadModel(
            type="bar",
            title=f"Top {col.name} theo tổng {weight_col.name}",
            subtitle=f"{unique_total} nhóm • Tổng: {_num(grand_total):g}",
            columns=cols,
            data={"items": items},
            stats={"count": int(n), "missing": int(missing), "unique": int(unique_total)},
            meta=ChartMeta(rowsUsed=int(n), sampled=False),
        )

    s = df[col.name]
    non_null = s.drop_nulls().cast(pl.Utf8)
    n = non_null.len()
    missing = total - n

    if n == 0:
        return ChartPayloadModel(
            type="bar",
            title=f"Tần suất {col.name}",
            columns=[col],
            data={"items": []},
            stats={"count": 0, "missing": missing, "unique": 0},
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    vc = non_null.value_counts(sort=True)
    val_col, cnt_col = vc.columns[0], vc.columns[1]
    unique_total = vc.height
    top_df = vc.head(options.topN)

    items = []
    top_sum = 0
    for row in top_df.select([val_col, cnt_col]).iter_rows():
        cnt = int(row[1])
        top_sum += cnt
        items.append(
            {
                "label": str(row[0]),
                "count": cnt,
                "ratio": round(cnt / n, 4),
                "isOther": False,
            }
        )

    other_cnt = n - top_sum
    if other_cnt > 0:
        items.append(
            {
                "label": f"Khác ({unique_total - options.topN} nhóm)",
                "count": int(other_cnt),
                "ratio": round(other_cnt / n, 4),
                "isOther": True,
            }
        )

    return ChartPayloadModel(
        type="bar",
        title=f"Top giá trị {col.name}",
        subtitle=f"{unique_total} nhóm duy nhất • {n} dòng hợp lệ",
        columns=[col],
        data={"items": items},
        stats={"count": int(n), "missing": int(missing), "unique": int(unique_total)},
        meta=ChartMeta(rowsUsed=int(n), sampled=False),
    )


def _choose_interval(
    span_seconds: float,
    requested: Literal["auto", "hour", "day", "week", "month"],
) -> tuple[str, str]:
    if requested != "auto":
        mapping = {
            "hour": ("1h", "hour"),
            "day": ("1d", "day"),
            "week": ("1w", "week"),
            "month": ("1mo", "month"),
        }
        return mapping[requested]
    days = span_seconds / 86400.0
    if days <= 3:
        return ("1h", "hour")
    if days <= 120:
        return ("1d", "day")
    if days <= 730:
        return ("1w", "week")
    return ("1mo", "month")


def _lttb_downsample(
    points: list[dict[str, Any]],
    threshold: int = 1000,
) -> list[dict[str, Any]]:
    n = len(points)
    if n <= threshold or threshold < 3:
        return points
    sampled = [points[0]]
    every = (n - 2) / (threshold - 2)
    a = 0
    for i in range(threshold - 2):
        avg_start = math.floor((i + 1) * every) + 1
        avg_end = min(math.floor((i + 2) * every) + 1, n)
        avg_x = (avg_start + avg_end) / 2.0
        vals = [p["value"] or 0.0 for p in points[avg_start:avg_end]]
        avg_y = sum(vals) / len(vals) if vals else 0.0

        range_offs = math.floor(i * every) + 1
        range_to = min(math.floor((i + 1) * every) + 1, n - 1)
        ax = float(a)
        ay = float(points[a]["value"] or 0.0)

        max_area = -1.0
        next_a = range_offs
        for idx in range(range_offs, max(range_offs + 1, range_to)):
            val = float(points[idx]["value"] or 0.0)
            area = abs((ax - avg_x) * (val - ay) - (ax - idx) * (avg_y - ay))
            if area > max_area:
                max_area = area
                next_a = idx
        sampled.append(points[next_a])
        a = next_a

    sampled.append(points[-1])
    return sampled


def _build_timeseries(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    dt_col = next((c for c in cols if c.kind == "datetime"), cols[0])
    val_col = next(
        (c for c in cols if c.name != dt_col.name and c.kind == "numeric"), None
    )

    raw_dt = df[dt_col.name]
    if raw_dt.dtype in (pl.Datetime, pl.Date):
        parsed_dt = raw_dt.cast(pl.Datetime)
    else:
        parsed_dt = raw_dt.cast(pl.Utf8).str.to_datetime(strict=False)

    if val_col is not None:
        work = pl.DataFrame(
            {
                "_t": parsed_dt,
                "_v": df[val_col.name].cast(pl.Float64, strict=False),
            }
        ).drop_nulls(["_t", "_v"])
        metric: Literal["count", "sum"] = "sum"
        title = f"Tổng {val_col.name} theo {dt_col.name}"
    else:
        work = pl.DataFrame({"_t": parsed_dt}).drop_nulls(["_t"])
        metric = "count"
        title = f"Số bản ghi theo {dt_col.name}"

    rows_used = work.height
    missing = df.height - rows_used
    if rows_used == 0:
        return ChartPayloadModel(
            type="timeseries",
            title=title,
            columns=cols,
            data={"interval": "day", "points": []},
            stats={
                "count": 0,
                "missing": missing,
                "minDate": "",
                "maxDate": "",
                "metric": metric,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    work = work.sort("_t")
    min_dt: dt.datetime = work["_t"].min()  # type: ignore[assignment]
    max_dt: dt.datetime = work["_t"].max()  # type: ignore[assignment]
    span_sec = max(0.0, (max_dt - min_dt).total_seconds())
    every_str, interval_label = _choose_interval(span_sec, options.resample)

    if metric == "sum":
        agg = work.group_by_dynamic("_t", every=every_str).agg(
            pl.col("_v").sum().alias("val")
        )
    else:
        agg = work.group_by_dynamic("_t", every=every_str).agg(pl.len().alias("val"))

    bucket_map: dict[dt.datetime, float] = {
        row[0]: _num(row[1]) for row in agg.select(["_t", "val"]).iter_rows()
    }

    points: list[dict[str, Any]] = []
    if every_str in ("1h", "1d") and len(bucket_map) >= 2:
        step = dt.timedelta(hours=1) if every_str == "1h" else dt.timedelta(days=1)
        sorted_keys = sorted(bucket_map.keys())
        total_steps = int((sorted_keys[-1] - sorted_keys[0]) / step) + 1
        if total_steps <= 400:
            cur = sorted_keys[0]
            end = sorted_keys[-1]
            while cur <= end:
                points.append(
                    {
                        "t": cur.isoformat(),
                        "value": bucket_map.get(cur, None),
                    }
                )
                cur += step

    if not points:
        points = [
            {"t": k.isoformat(), "value": bucket_map[k]}
            for k in sorted(bucket_map.keys())
        ]

    sampled = False
    if len(points) > 1200:
        points = _lttb_downsample(points, threshold=1000)
        sampled = True

    return ChartPayloadModel(
        type="timeseries",
        title=title,
        subtitle=f"Độ chi tiết: {interval_label} • {rows_used} bản ghi (kéo chuột để zoom)",
        columns=cols,
        data={"interval": interval_label, "points": points},
        stats={
            "count": rows_used,
            "missing": missing,
            "minDate": min_dt.isoformat(),
            "maxDate": max_dt.isoformat(),
            "metric": metric,
        },
        meta=ChartMeta(rowsUsed=rows_used, sampled=sampled),
    )


def _build_scatter(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
) -> ChartPayloadModel:
    if len(cols) < 2:
        raise ValueError("Biểu đồ Scatter cần chọn ít nhất 2 cột số (trục X và trục Y).")

    num_cols = [c for c in cols if c.kind == "numeric"]
    if len(num_cols) >= 2:
        x_col, y_col = num_cols[0], num_cols[1]
    else:
        x_col, y_col = cols[0], cols[1]
    grp_col = next(
        (c for c in cols if c.name not in (x_col.name, y_col.name)),
        None,
    )

    select_exprs = [
        pl.col(x_col.name).cast(pl.Float64, strict=False).alias("_x"),
        pl.col(y_col.name).cast(pl.Float64, strict=False).alias("_y"),
    ]
    if grp_col is not None:
        select_exprs.append(
            pl.col(grp_col.name).cast(pl.Utf8).fill_null("(Thiếu)").alias("_g")
        )

    work = (
        df.with_row_index("_idx")
        .select(["_idx", *select_exprs])
        .drop_nulls(["_x", "_y"])
        .filter(pl.col("_x").is_finite() & pl.col("_y").is_finite())
    )

    n = work.height
    missing = df.height - n
    if n == 0:
        return ChartPayloadModel(
            type="scatter",
            title=f"Tương quan {x_col.name} × {y_col.name}",
            columns=cols,
            data={"points": [], "densityBins": [], "regression": None},
            stats={
                "count": 0,
                "missing": missing,
                "pearsonR": 0.0,
                "spearmanRho": 0.0,
                "rSquared": 0.0,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    pearson_r = 0.0
    spearman_rho = 0.0
    regression: dict[str, float] | None = None

    x_min = float(work["_x"].min())  # type: ignore[arg-type]
    x_max = float(work["_x"].max())  # type: ignore[arg-type]
    y_min = float(work["_y"].min())  # type: ignore[arg-type]
    y_max = float(work["_y"].max())  # type: ignore[arg-type]

    if n >= 2 and x_max > x_min and y_max > y_min:
        corr_row = work.select(
            [
                pl.corr("_x", "_y", method="pearson").alias("pr"),
                pl.corr("_x", "_y", method="spearman").alias("sr"),
            ]
        ).row(0)
        pearson_r = _num(corr_row[0])
        spearman_rho = _num(corr_row[1])

        mean_x = float(work["_x"].mean())  # type: ignore[arg-type]
        mean_y = float(work["_y"].mean())  # type: ignore[arg-type]
        std_x = float(work["_x"].std() or 0.0)
        std_y = float(work["_y"].std() or 0.0)
        if std_x > 1e-12:
            slope = pearson_r * (std_y / std_x)
            intercept = mean_y - slope * mean_x
            regression = {
                "slope": _num(slope, 6),
                "intercept": _num(intercept, 4),
                "xMin": _num(x_min),
                "xMax": _num(x_max),
            }

    r_squared = _num(pearson_r * pearson_r)

    # Compute 2D density grid (20x20) vectorized in Polars when there is spread
    density_bins: list[dict[str, Any]] = []
    if n >= 10 and x_max > x_min and y_max > y_min:
        grid_n = 20
        dx = (x_max - x_min) / grid_n
        dy = (y_max - y_min) / grid_n
        binned = (
            work.with_columns(
                [
                    ((pl.col("_x") - x_min) / dx).floor().clip(0, grid_n - 1).cast(pl.Int32).alias("_bx"),
                    ((pl.col("_y") - y_min) / dy).floor().clip(0, grid_n - 1).cast(pl.Int32).alias("_by"),
                ]
            )
            .group_by(["_bx", "_by"])
            .agg(pl.len().alias("cnt"))
        )
        for bx, by, cnt in binned.select(["_bx", "_by", "cnt"]).iter_rows():
            density_bins.append(
                {
                    "x0": _num(x_min + int(bx) * dx),
                    "x1": _num(x_min + (int(bx) + 1) * dx),
                    "y0": _num(y_min + int(by) * dy),
                    "y1": _num(y_min + (int(by) + 1) * dy),
                    "count": int(cnt),
                }
            )

    top_groups_set: set[str] | None = None
    if grp_col is not None:
        top_groups_set = set(
            work.group_by("_g")
            .len()
            .sort("len", descending=True)
            .head(8)["_g"]
            .to_list()
        )

    sampled = n > 2000
    sample_df = work.sample(n=2000, seed=42) if sampled else work

    points: list[dict[str, Any]] = []
    if grp_col is not None and top_groups_set is not None:
        for idx_v, xv, yv, gv in sample_df.select(["_idx", "_x", "_y", "_g"]).iter_rows():
            g_str = str(gv)
            points.append(
                {
                    "x": _num(xv),
                    "y": _num(yv),
                    "group": g_str if g_str in top_groups_set else "Khác",
                    "rowIndex": int(idx_v),
                }
            )
    else:
        for idx_v, xv, yv in sample_df.select(["_idx", "_x", "_y"]).iter_rows():
            points.append(
                {
                    "x": _num(xv),
                    "y": _num(yv),
                    "rowIndex": int(idx_v),
                }
            )

    title = (
        f"Phân tán {x_col.name} × {y_col.name} (màu: {grp_col.name})"
        if grp_col
        else f"Phân tán {x_col.name} × {y_col.name}"
    )

    return ChartPayloadModel(
        type="scatter",
        title=title,
        subtitle=f"Pearson r = {pearson_r:+.3f} • Spearman ρ = {spearman_rho:+.3f} • R² = {r_squared:.3f}",
        columns=cols,
        data={
            "points": points,
            "densityBins": density_bins,
            "regression": regression,
        },
        stats={
            "count": int(n),
            "missing": int(missing),
            "pearsonR": pearson_r,
            "spearmanRho": spearman_rho,
            "rSquared": r_squared,
        },
        meta=ChartMeta(rowsUsed=int(n), sampled=sampled),
    )


def _build_heatmap(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    all_overrides: dict[str, ColumnSemanticType],
    options: ChartOptions,
) -> ChartPayloadModel:
    is_corr = len(cols) == 0 or (
        len(cols) >= 2 and all(c.kind == "numeric" for c in cols)
    )

    if is_corr:
        if len(cols) >= 2:
            target_cols = cols[:15]
        else:
            target_cols = []
            for c_name in df.columns:
                k, _, u = _resolve_semantics(df, c_name, all_overrides, {})
                if k == "numeric":
                    target_cols.append(ChartColumnInfo(name=c_name, kind="numeric", unit=u))
                if len(target_cols) >= 15:
                    break

        if len(target_cols) < 2:
            if df.width >= 2:
                fallback_cols = [
                    ChartColumnInfo(
                        name=c_name,
                        kind=_resolve_semantics(df, c_name, all_overrides, {})[0],
                    )
                    for c_name in df.columns[:2]
                ]
                return _build_crosstab_heatmap(df, fallback_cols, options)
            return ChartPayloadModel(
                type="heatmap",
                title="Ma trận tương quan (cần ít nhất 2 cột số)",
                columns=target_cols,
                data={"mode": "correlation", "xLabels": [], "yLabels": [], "cells": []},
                stats={
                    "count": 0,
                    "missing": df.height,
                    "minValue": 0.0,
                    "maxValue": 0.0,
                    "metric": "pearson",
                },
                meta=ChartMeta(rowsUsed=0, sampled=False),
            )

        names = [c.name for c in target_cols]
        num_df = df.select(
            [pl.col(nm).cast(pl.Float64, strict=False).alias(nm) for nm in names]
        )

        cells: list[dict[str, Any]] = []
        min_v = 1.0
        max_v = -1.0
        for y_nm in names:
            for x_nm in names:
                if x_nm == y_nm:
                    valid_cnt = int(num_df[x_nm].drop_nulls().len())
                    val = 1.0 if valid_cnt > 0 else 0.0
                else:
                    pair = num_df.select([x_nm, y_nm]).drop_nulls()
                    valid_cnt = pair.height
                    if valid_cnt >= 2:
                        sx = float(pair[x_nm].std() or 0.0)
                        sy = float(pair[y_nm].std() or 0.0)
                        if sx > 1e-12 and sy > 1e-12:
                            r_raw = pair.select(pl.corr(x_nm, y_nm, method="pearson")).item()
                            val = _num(r_raw)
                        else:
                            val = 0.0
                    else:
                        val = 0.0
                min_v = min(min_v, val)
                max_v = max(max_v, val)
                cells.append({"x": x_nm, "y": y_nm, "value": val, "count": valid_cnt})

        return ChartPayloadModel(
            type="heatmap",
            title="Ma trận Tương quan Pearson giữa các cột số",
            subtitle=f"{len(names)}×{len(names)} biến số • Thang từ -1.0 (nghịch) đến +1.0 (thuận)",
            columns=target_cols,
            data={
                "mode": "correlation",
                "xLabels": names,
                "yLabels": names,
                "cells": cells,
            },
            stats={
                "count": df.height,
                "missing": 0,
                "minValue": _num(min_v),
                "maxValue": _num(max_v),
                "metric": "pearson",
            },
            meta=ChartMeta(rowsUsed=df.height, sampled=False),
        )

    if len(cols) < 2:
        raise ValueError(
            "Biểu đồ Heatmap cần chọn 2 cột để lập bảng chéo (hoặc để 0 cột để vẽ Ma trận tương quan)."
        )
    return _build_crosstab_heatmap(df, cols, options)


def _build_crosstab_heatmap(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    x_col, y_col = cols[0], cols[1]
    val_col = (
        cols[2]
        if len(cols) >= 3 and cols[2].kind == "numeric"
        else None
    )

    cap = min(max(4, options.topN), 12)
    select_exprs = [
        pl.col(x_col.name).cast(pl.Utf8).alias("_x"),
        pl.col(y_col.name).cast(pl.Utf8).alias("_y"),
    ]
    if val_col is not None:
        select_exprs.append(pl.col(val_col.name).cast(pl.Float64, strict=False).alias("_v"))

    work = df.select(select_exprs).drop_nulls(
        ["_x", "_y", *(["_v"] if val_col else [])]
    )
    rows_used = work.height
    missing = df.height - rows_used

    if rows_used == 0:
        return ChartPayloadModel(
            type="heatmap",
            title=f"Bảng chéo {y_col.name} × {x_col.name}",
            columns=cols,
            data={"mode": "crosstab", "xLabels": [], "yLabels": [], "cells": []},
            stats={
                "count": 0,
                "missing": missing,
                "minValue": 0.0,
                "maxValue": 0.0,
                "metric": "mean" if val_col else "count",
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    top_x = [
        str(v)
        for v in work.group_by("_x").len().sort("len", descending=True).head(cap)["_x"].to_list()
    ]
    top_y = [
        str(v)
        for v in work.group_by("_y").len().sort("len", descending=True).head(cap)["_y"].to_list()
    ]

    filtered = work.filter(pl.col("_x").is_in(top_x) & pl.col("_y").is_in(top_y))
    if val_col is not None:
        agg = filtered.group_by(["_x", "_y"]).agg(
            [pl.col("_v").mean().alias("val"), pl.len().alias("cnt")]
        )
        metric: Literal["count", "mean"] = "mean"
        title = f"Trung bình {val_col.name} theo {y_col.name} × {x_col.name}"
    else:
        agg = filtered.group_by(["_x", "_y"]).agg(
            [pl.len().cast(pl.Float64).alias("val"), pl.len().alias("cnt")]
        )
        metric = "count"
        title = f"Mật độ giao cắt {y_col.name} × {x_col.name}"

    lookup: dict[tuple[str, str], tuple[float, int]] = {
        (str(r[0]), str(r[1])): (_num(r[2]), int(r[3]))
        for r in agg.select(["_x", "_y", "val", "cnt"]).iter_rows()
    }

    cells: list[dict[str, Any]] = []
    values_list: list[float] = []
    for y_lbl in top_y:
        for x_lbl in top_x:
            val, cnt = lookup.get((x_lbl, y_lbl), (0.0, 0))
            values_list.append(val)
            cells.append({"x": x_lbl, "y": y_lbl, "value": val, "count": cnt})

    return ChartPayloadModel(
        type="heatmap",
        title=title,
        subtitle=f"{len(top_y)}×{len(top_x)} nhóm hàng đầu • {rows_used} dòng hợp lệ",
        columns=cols,
        data={
            "mode": "crosstab",
            "xLabels": top_x,
            "yLabels": top_y,
            "cells": cells,
        },
        stats={
            "count": rows_used,
            "missing": missing,
            "minValue": _num(min(values_list) if values_list else 0.0),
            "maxValue": _num(max(values_list) if values_list else 0.0),
            "metric": metric,
        },
        meta=ChartMeta(rowsUsed=rows_used, sampled=False),
    )


def _build_treemap(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    if len(cols) == 0:
        raise ValueError("Biểu đồ Treemap cần chọn ít nhất 1 cột phân nhóm.")

    # Separate categorical/grouping columns (1..2) from optional numeric weight column regardless of order
    num_cols = [c for c in cols if c.kind == "numeric"]
    cat_cols = [c for c in cols if c.kind != "numeric"]
    if not cat_cols:
        raise ValueError("Biểu đồ Treemap cần ít nhất 1 cột phân nhóm (không phải cột số đơn thuần).")
    weight_col: ChartColumnInfo | None = num_cols[0] if num_cols else None
    group_cols: list[ChartColumnInfo] = cat_cols[:2]

    g1 = group_cols[0]
    g2 = group_cols[1] if len(group_cols) >= 2 else None

    select_exprs = [pl.col(g1.name).cast(pl.Utf8).alias("_g1")]
    if g2 is not None:
        select_exprs.append(pl.col(g2.name).cast(pl.Utf8).fill_null("(Khác)").alias("_g2"))
    if weight_col is not None:
        select_exprs.append(
            pl.col(weight_col.name).cast(pl.Float64, strict=False).alias("_w")
        )

    work = df.select(select_exprs).drop_nulls(
        ["_g1", *(["_w"] if weight_col else [])]
    )
    if weight_col is not None:
        work = work.filter(pl.col("_w").is_finite() & (pl.col("_w") > 0))

    rows_used = work.height
    missing = df.height - rows_used
    metric: Literal["count", "sum"] = "sum" if weight_col is not None else "count"

    if rows_used == 0:
        return ChartPayloadModel(
            type="treemap",
            title=f"Cấu trúc Treemap {g1.name}",
            columns=cols,
            data={"root": {"name": "root", "children": []}},
            stats={
                "count": 0,
                "missing": missing,
                "leafCount": 0,
                "totalValue": 0.0,
                "metric": metric,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    cap = max(4, min(options.topN, 16))
    children_nodes: list[dict[str, Any]] = []
    leaf_count = 0

    if g2 is None:
        agg = (
            work.group_by("_g1")
            .agg(pl.col("_w").sum().alias("val") if weight_col else pl.len().cast(pl.Float64).alias("val"))
            .sort("val", descending=True)
        )
        total_val = float(agg["val"].sum() or 0.0)
        top_df = agg.head(cap)
        top_sum = 0.0
        for nm, val in top_df.select(["_g1", "val"]).iter_rows():
            fv = _num(val)
            top_sum += float(val)
            children_nodes.append({"name": str(nm), "value": fv})
            leaf_count += 1
        rem = total_val - top_sum
        if rem > 1e-6 and agg.height > cap:
            children_nodes.append(
                {"name": f"Khác ({agg.height - cap} nhóm)", "value": _num(rem)}
            )
            leaf_count += 1
        title = (
            f"Tỷ trọng {weight_col.name} theo {g1.name}"
            if weight_col
            else f"Cơ cấu {g1.name}"
        )
    else:
        parent_agg = (
            work.group_by("_g1")
            .agg(pl.col("_w").sum().alias("val") if weight_col else pl.len().cast(pl.Float64).alias("val"))
            .sort("val", descending=True)
        )
        total_val = float(parent_agg["val"].sum() or 0.0)
        parent_cap = min(cap, 10)
        top_parents_df = parent_agg.head(parent_cap)
        top_parents = [str(x) for x in top_parents_df["_g1"].to_list()]
        top_parent_sum = float(top_parents_df["val"].sum() or 0.0)

        sub_work = work.filter(pl.col("_g1").is_in(top_parents))
        pair_agg = (
            sub_work.group_by(["_g1", "_g2"])
            .agg(pl.col("_w").sum().alias("val") if weight_col else pl.len().cast(pl.Float64).alias("val"))
            .sort("val", descending=True)
        )
        for p_name, p_total_raw in top_parents_df.select(["_g1", "val"]).iter_rows():
            p_str = str(p_name)
            p_all = pair_agg.filter(pl.col("_g1") == p_str)
            p_rows = p_all.head(8)
            sub_children = []
            sub_sum = 0.0
            for sub_nm, val in p_rows.select(["_g2", "val"]).iter_rows():
                fv = _num(val)
                if fv > 0:
                    sub_children.append({"name": str(sub_nm), "value": fv})
                    sub_sum += float(val)
                    leaf_count += 1
            sub_rem = float(p_total_raw) - sub_sum
            if sub_rem > 1e-6 and p_all.height > 8:
                sub_children.append({"name": "Khác", "value": _num(sub_rem)})
                leaf_count += 1
            if sub_children:
                children_nodes.append({"name": p_str, "children": sub_children})

        rem_parents_val = total_val - top_parent_sum
        if rem_parents_val > 1e-6 and parent_agg.height > parent_cap:
            children_nodes.append(
                {
                    "name": f"Khác ({parent_agg.height - parent_cap} nhóm)",
                    "value": _num(rem_parents_val),
                }
            )
            leaf_count += 1
        title = (
            f"Phân cấp {g1.name} → {g2.name} (theo {weight_col.name})"
            if weight_col
            else f"Phân cấp {g1.name} → {g2.name}"
        )

    return ChartPayloadModel(
        type="treemap",
        title=title,
        subtitle=f"{leaf_count} ô phân cấp • Tổng: {_num(total_val):g}",
        columns=cols,
        data={"root": {"name": "root", "children": children_nodes}},
        stats={
            "count": rows_used,
            "missing": missing,
            "leafCount": leaf_count,
            "totalValue": _num(total_val),
            "metric": metric,
        },
        meta=ChartMeta(rowsUsed=rows_used, sampled=False),
    )


def _build_donut(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    options: ChartOptions,
) -> ChartPayloadModel:
    if len(cols) == 0:
        raise ValueError("Biểu đồ Donut cần chọn ít nhất 1 cột phân loại hoặc boolean.")

    num_cols = [c for c in cols if c.kind == "numeric"]
    cat_cols = [c for c in cols if c.kind != "numeric"]
    cat_col = cat_cols[0] if cat_cols else cols[0]
    weight_col = (
        num_cols[0]
        if num_cols and cat_cols
        else (cols[1] if len(cols) >= 2 and cols[1].kind == "numeric" else None)
    )
    metric: Literal["count", "sum"] = "sum" if weight_col is not None else "count"

    if weight_col is not None:
        work = (
            df.select(
                [
                    pl.col(cat_col.name).cast(pl.Utf8).alias("_k"),
                    pl.col(weight_col.name).cast(pl.Float64, strict=False).alias("_w"),
                ]
            )
            .drop_nulls(["_k", "_w"])
            .filter(pl.col("_w").is_finite() & (pl.col("_w") >= 0))
        )
    else:
        work = df.select([pl.col(cat_col.name).cast(pl.Utf8).alias("_k")]).drop_nulls(["_k"])

    rows_used = work.height
    missing = df.height - rows_used
    if rows_used == 0:
        return ChartPayloadModel(
            type="donut",
            title=f"Tỷ trọng {cat_col.name}",
            columns=cols,
            data={"slices": []},
            stats={
                "count": 0,
                "missing": missing,
                "unique": 0,
                "totalValue": 0.0,
                "metric": metric,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    agg = (
        work.group_by("_k")
        .agg(pl.col("_w").sum().alias("val") if weight_col else pl.len().cast(pl.Float64).alias("val"))
        .sort("val", descending=True)
    )
    unique_total = agg.height
    total_val = float(agg["val"].sum() or 0.0)
    cap = min(max(3, options.topN), 8)
    top_df = agg.head(cap)

    slices: list[dict[str, Any]] = []
    top_sum = 0.0
    for lbl, val in top_df.select(["_k", "val"]).iter_rows():
        fv = float(val)
        top_sum += fv
        slices.append(
            {
                "label": str(lbl),
                "value": _num(fv),
                "ratio": round(fv / total_val, 4) if total_val > 0 else 0.0,
                "isOther": False,
            }
        )

    rem = total_val - top_sum
    if rem > 1e-6 and unique_total > cap:
        slices.append(
            {
                "label": f"Khác ({unique_total - cap} nhóm)",
                "value": _num(rem),
                "ratio": round(rem / total_val, 4) if total_val > 0 else 0.0,
                "isOther": True,
            }
        )

    title = (
        f"Cơ cấu {weight_col.name} theo {cat_col.name}"
        if weight_col
        else f"Cơ cấu tỷ trọng {cat_col.name}"
    )

    return ChartPayloadModel(
        type="donut",
        title=title,
        subtitle=f"{unique_total} nhóm • {rows_used} dòng hợp lệ",
        columns=cols,
        data={"slices": slices},
        stats={
            "count": rows_used,
            "missing": missing,
            "unique": int(unique_total),
            "totalValue": _num(total_val),
            "metric": metric,
        },
        meta=ChartMeta(rowsUsed=rows_used, sampled=False),
    )


def _sort_likert_categories(raw_cats: list[str]) -> tuple[list[str], int | None]:
    if not raw_cats:
        return [], None

    # 1. Pure numeric scale (e.g. "1", "2", "3", "4", "5")
    parsed_nums: list[tuple[float, str]] = []
    all_num = True
    for c in raw_cats:
        try:
            parsed_nums.append((float(c), c))
        except ValueError:
            all_num = False
            break
    if all_num:
        ordered = [c for _, c in sorted(parsed_nums, key=lambda x: x[0])]
        neutral = len(ordered) // 2 if len(ordered) >= 3 and len(ordered) % 2 == 1 else None
        return ordered, neutral

    # 2. Keyword scoring
    scored: list[tuple[int, str]] = []
    matched = 0
    for c in raw_cats:
        low = c.strip().lower()
        score = 3
        found = False
        for kw, sc in _LIKERT_SCORE_KEYWORDS:
            if kw in low:
                score = sc
                found = True
                break
        if found:
            matched += 1
        scored.append((score, c))

    if matched > 0:
        scored.sort(key=lambda x: (x[0], x[1]))
        ordered = [c for _, c in scored]
        neutral_idx = next(
            (idx for idx, (sc, _) in enumerate(scored) if sc == 3),
            len(ordered) // 2 if len(ordered) >= 3 and len(ordered) % 2 == 1 else None,
        )
        return ordered, neutral_idx

    ordered = sorted(raw_cats)
    neutral = len(ordered) // 2 if len(ordered) >= 3 and len(ordered) % 2 == 1 else None
    return ordered, neutral


def _build_likert(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    all_overrides: dict[str, ColumnSemanticType],
) -> ChartPayloadModel:
    target_cols = cols
    if len(target_cols) == 0:
        discovered: list[ChartColumnInfo] = []
        for c_name in df.columns:
            k, _, _ = _resolve_semantics(df, c_name, all_overrides, {})
            if k == "ordinal":
                discovered.append(ChartColumnInfo(name=c_name, kind="ordinal"))
            if len(discovered) >= 10:
                break
        if not discovered:
            for c_name in df.columns:
                k, _, _ = _resolve_semantics(df, c_name, all_overrides, {})
                if k in ("categorical", "boolean") and df[c_name].drop_nulls().n_unique() <= 7:
                    discovered.append(ChartColumnInfo(name=c_name, kind=k))
                if len(discovered) >= 8:
                    break
        target_cols = discovered

    if not target_cols:
        raise ValueError("Không tìm thấy cột thang đo thứ tự / Likert phù hợp để vẽ.")

    union_cats: set[str] = set()
    per_col_counts: list[tuple[str, dict[str, int], int]] = []
    max_rows_used = 0

    for col in target_cols[:10]:
        s = df[col.name].drop_nulls().cast(pl.Utf8)
        n = s.len()
        if n == 0:
            continue
        max_rows_used = max(max_rows_used, n)
        vc = s.value_counts(sort=True).head(9)
        c_map = {str(r[0]): int(r[1]) for r in vc.iter_rows()}
        union_cats.update(c_map.keys())
        per_col_counts.append((col.name, c_map, sum(c_map.values())))

    if not per_col_counts:
        return ChartPayloadModel(
            type="likert",
            title="Phân phối thang đo Likert",
            columns=target_cols,
            data={"categories": [], "neutralIndex": None, "items": []},
            stats={"questionCount": 0, "rowsUsed": 0},
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    categories, neutral_idx = _sort_likert_categories(list(union_cats))
    m = len(categories)
    mid = neutral_idx if neutral_idx is not None else m // 2

    items: list[dict[str, Any]] = []
    for q_name, c_map, total_q in per_col_counts:
        if total_q <= 0:
            continue
        segments: list[dict[str, Any]] = []
        neg_ratio = 0.0
        pos_ratio = 0.0
        for idx, cat in enumerate(categories):
            cnt = c_map.get(cat, 0)
            ratio = round(cnt / total_q, 4)
            segments.append({"category": cat, "count": cnt, "ratio": ratio})
            if neutral_idx is not None:
                if idx < neutral_idx:
                    neg_ratio += ratio
                elif idx > neutral_idx:
                    pos_ratio += ratio
            else:
                if idx < mid:
                    neg_ratio += ratio
                else:
                    pos_ratio += ratio

        items.append(
            {
                "question": q_name,
                "total": total_q,
                "netAgreement": _num((pos_ratio - neg_ratio) * 100.0, 1),
                "segments": segments,
            }
        )

    title = (
        f"Phân kỳ thang đo Likert: {items[0]['question']}"
        if len(items) == 1
        else f"So sánh phân kỳ Likert ({len(items)} tiêu chí)"
    )

    return ChartPayloadModel(
        type="likert",
        title=title,
        subtitle=f"{len(categories)} mức độ • Căn trục 0% tại mức trung lập",
        columns=target_cols,
        data={
            "categories": categories,
            "neutralIndex": neutral_idx,
            "items": items,
        },
        stats={
            "questionCount": len(items),
            "rowsUsed": max_rows_used,
        },
        meta=ChartMeta(rowsUsed=max_rows_used, sampled=False),
    )


def _build_qqplot(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
) -> ChartPayloadModel:
    if len(cols) == 0:
        raise ValueError("Biểu đồ QQ-Plot cần chọn 1 cột số.")

    col = next((c for c in cols if c.kind == "numeric"), cols[0])
    s = df[col.name].cast(pl.Float64, strict=False)
    valid = s.drop_nulls().filter(s.drop_nulls().is_finite()).sort()
    n = valid.len()
    missing = df.height - n

    if n < 3:
        return ChartPayloadModel(
            type="qqplot",
            title=f"Kiểm tra chuẩn tắc QQ-Plot: {col.name}",
            columns=[col],
            data={
                "points": [],
                "line": {"slope": 1.0, "intercept": 0.0, "minTheoretical": -2.0, "maxTheoretical": 2.0},
            },
            stats={
                "count": int(n),
                "missing": int(missing),
                "mean": 0.0,
                "std": 0.0,
                "skew": 0.0,
                "kurtosis": 0.0,
            },
            meta=ChartMeta(rowsUsed=int(n), sampled=False),
        )

    mean_v = float(valid.mean())  # type: ignore[arg-type]
    raw_std = valid.std()
    std_v = float(raw_std) if raw_std is not None else 0.0
    skew_v = _num(valid.skew())
    kurt_v = _num(valid.kurtosis() if n >= 4 else 0.0)

    m = min(n, 200)
    sampled = n > m
    vals = valid.to_list()
    points: list[dict[str, float]] = []
    for i in range(m):
        p = (i + 0.5) / m
        z = _STD_NORMAL.inv_cdf(p)
        raw_idx = min(n - 1, int(p * n)) if sampled else i
        points.append(
            {
                "theoretical": _num(z),
                "sample": _num(vals[raw_idx]),
            }
        )

    min_z = points[0]["theoretical"]
    max_z = points[-1]["theoretical"]

    return ChartPayloadModel(
        type="qqplot",
        title=f"Kiểm tra chuẩn tắc QQ-Plot: {col.name}",
        subtitle=f"Độ lệch (Skew) = {skew_v:+.2f} • Độ nhọn (Kurtosis) = {kurt_v:+.2f}",
        columns=[col],
        data={
            "points": points,
            "line": {
                "slope": _num(std_v),
                "intercept": _num(mean_v),
                "minTheoretical": min_z,
                "maxTheoretical": max_z,
            },
        },
        stats={
            "count": int(n),
            "missing": int(missing),
            "mean": _num(mean_v),
            "std": _num(std_v),
            "skew": skew_v,
            "kurtosis": kurt_v,
        },
        meta=ChartMeta(rowsUsed=int(n), sampled=sampled),
    )


def _build_missing_matrix(
    df: pl.DataFrame,
    cols: list[ChartColumnInfo],
    all_overrides: dict[str, ColumnSemanticType],
) -> ChartPayloadModel:
    if len(cols) > 0:
        target_cols = cols[:30]
    else:
        target_cols = [
            ChartColumnInfo(
                name=nm,
                kind=_resolve_semantics(df, nm, all_overrides, {})[0],
            )
            for nm in df.columns[:30]
        ]

    total_rows = df.height
    actual_total_cols = df.width
    total_cols = len(target_cols)
    if total_rows == 0 or total_cols == 0:
        return ChartPayloadModel(
            type="missing_matrix",
            title="Bản đồ Dữ liệu Thiếu (Missing Matrix)",
            columns=target_cols,
            data={"columns": [], "rowBands": 0, "rowSpan": 1, "grid": []},
            stats={
                "totalRows": total_rows,
                "totalCols": actual_total_cols,
                "rowsWithAnyMissing": 0,
                "overallMissingRatio": 0.0,
            },
            meta=ChartMeta(rowsUsed=0, sampled=False),
        )

    col_names = [c.name for c in target_cols]
    null_df = df.select([pl.col(nm).is_null().cast(pl.Float64).alias(nm) for nm in col_names])

    col_summaries: list[dict[str, Any]] = []
    total_missing_cells = 0
    for nm in col_names:
        mc = int(null_df[nm].sum() or 0)
        total_missing_cells += mc
        col_summaries.append(
            {
                "name": nm,
                "missingCount": mc,
                "missingRatio": round(mc / total_rows, 4),
            }
        )

    any_missing_rows = int(
        df.select(pl.any_horizontal([pl.col(nm).is_null() for nm in col_names])).to_series().sum()
        or 0
    )

    row_bands = min(total_rows, 120)
    row_span = max(1, math.ceil(total_rows / row_bands))
    banded = (
        null_df.with_row_index("_r")
        .with_columns((pl.col("_r") // row_span).alias("_band"))
        .group_by("_band", maintain_order=True)
        .agg([pl.col(nm).mean().alias(nm) for nm in col_names])
    )

    grid: list[list[float]] = [
        [round(float(v or 0.0), 3) for v in row]
        for row in banded.select(col_names).iter_rows()
    ]

    overall_ratio = round(total_missing_cells / (total_rows * total_cols), 4)

    col_limit_note = (
        f" • Hiển thị {total_cols}/{actual_total_cols} cột đầu"
        if actual_total_cols > total_cols and len(cols) == 0
        else ""
    )

    return ChartPayloadModel(
        type="missing_matrix",
        title="Bản đồ Dữ liệu Thiếu (Canvas Missing Matrix)",
        subtitle=f"{any_missing_rows}/{total_rows} dòng có ô trống • Tỷ lệ thiếu chung: {overall_ratio * 100:.1f}%{col_limit_note}",
        columns=target_cols,
        data={
            "columns": col_summaries,
            "rowBands": len(grid),
            "rowSpan": row_span,
            "grid": grid,
        },
        stats={
            "totalRows": total_rows,
            "totalCols": actual_total_cols,
            "rowsWithAnyMissing": any_missing_rows,
            "overallMissingRatio": overall_ratio,
        },
        meta=ChartMeta(rowsUsed=total_rows, sampled=total_rows > row_bands),
    )


def build_chart_payload(
    df: pl.DataFrame,
    *,
    kind: ChartKindRequest,
    columns: list[str],
    column_types: dict[str, ColumnSemanticType],
    column_sub_types: dict[str, ColumnSubType] | None = None,
    options: ChartOptions,
) -> ChartPayloadModel:
    sub_overrides = column_sub_types or {}
    for c in columns:
        if c not in df.columns:
            raise ValueError(f"Column '{c}' does not exist in dataset")

    col_infos: list[ChartColumnInfo] = []
    resolved_subs: dict[str, ColumnSubType | None] = {}
    for c in columns:
        sem_kind, sem_sub, sem_unit = _resolve_semantics(
            df, c, column_types, sub_overrides
        )
        col_infos.append(ChartColumnInfo(name=c, kind=sem_kind, unit=sem_unit))
        resolved_subs[c] = sem_sub

    resolved_type: ChartType = (
        _recommend_chart_type(df, col_infos, resolved_subs, column_types)
        if kind == "auto"
        else kind
    )

    if resolved_type == "scatter":
        return _build_scatter(df, col_infos)
    if resolved_type == "heatmap":
        return _build_heatmap(df, col_infos, column_types, options)
    if resolved_type == "treemap":
        return _build_treemap(df, col_infos, options)
    if resolved_type == "donut":
        return _build_donut(df, col_infos, options)
    if resolved_type == "likert":
        return _build_likert(df, col_infos, column_types)
    if resolved_type == "qqplot":
        return _build_qqplot(df, col_infos)
    if resolved_type == "missing_matrix":
        return _build_missing_matrix(df, col_infos, column_types)

    if len(col_infos) == 0:
        raise ValueError(f"Biểu đồ '{resolved_type}' yêu cầu chọn ít nhất 1 cột.")

    if resolved_type == "histogram":
        return _build_histogram(df, col_infos[0], options)
    if resolved_type == "boxplot":
        return _build_boxplot(df, col_infos, options)
    if resolved_type == "timeseries":
        return _build_timeseries(df, col_infos, options)
    return _build_bar(df, col_infos, options)


def build_visual_board(
    df: pl.DataFrame,
    *,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> dict[str, Any]:
    """Build a complete zero-filter visual board in a single pass over the DataFrame."""
    type_overrides = column_types or {}
    sub_overrides = column_sub_types or {}
    default_opts = ChartOptions()

    resolved: list[tuple[str, ColumnSemanticType, ColumnSubType | None, int]] = []
    for col_name in df.columns:
        kind, sub, _ = _resolve_semantics(df, col_name, type_overrides, sub_overrides)
        n_uniq = int(df[col_name].drop_nulls().n_unique()) if df.height > 0 else 0
        resolved.append((col_name, kind, sub, n_uniq))

    numeric_cols = [c for c, k, _, u in resolved if k == "numeric" and u > 0]
    datetime_cols = [c for c, k, _, u in resolved if k == "datetime" and u > 0]
    ordinal_cols = [c for c, k, _, u in resolved if k == "ordinal" and u > 0]

    # Prefer currency / revenue-like column as primary quantitative measure
    primary_num: str | None = next(
        (c for c, k, s, u in resolved if k == "numeric" and s == "currency" and u > 0),
        numeric_cols[0] if numeric_cols else None,
    )

    items: list[dict[str, Any]] = []
    covered_cols: set[str] = set()
    used_counter = 0

    def _append_chart(
        *,
        section: Literal["overview", "relationships", "distributions"],
        kind: ChartKindRequest,
        cols: list[str],
        span: Literal[1, 2] = 1,
        col_ref: str | None = None,
        options: ChartOptions | None = None,
    ) -> ChartPayloadModel | None:
        nonlocal used_counter
        try:
            payload = build_chart_payload(
                df,
                kind=kind,
                columns=cols,
                column_types=type_overrides,
                column_sub_types=sub_overrides,
                options=options or default_opts,
            )
        except ValueError:
            return None

        if payload.meta.rowsUsed == 0 and payload.type != "missing_matrix":
            return None
        used_counter += 1
        items.append(
            {
                "id": f"vb-{section}-{payload.type}-{used_counter}",
                "section": section,
                "span": span,
                "columnRef": col_ref,
                "payload": payload.model_dump(),
            }
        )
        for c in cols:
            covered_cols.add(c)
        return payload

    # 1. OVERVIEW (dataset-wide)
    if df.height > 0 and df.width > 0:
        _append_chart(
            section="overview",
            kind="missing_matrix",
            cols=[],
            span=2,
        )

    if len(numeric_cols) >= 2:
        corr_span: Literal[1, 2] = 2 if len(numeric_cols) >= 5 else 1
        _append_chart(
            section="overview",
            kind="heatmap",
            cols=numeric_cols[:15],
            span=corr_span,
        )

    if ordinal_cols:
        _append_chart(
            section="overview",
            kind="likert",
            cols=ordinal_cols[:10],
            span=2 if len(ordinal_cols) >= 2 else 1,
            col_ref=ordinal_cols[0] if len(ordinal_cols) == 1 else None,
        )

    # 2. RELATIONSHIPS (cross-column multivariate)
    for dt_col in datetime_cols[:1]:
        ts_cols = [dt_col, primary_num] if primary_num else [dt_col]
        _append_chart(
            section="relationships",
            kind="timeseries",
            cols=ts_cols,
            span=2,
            col_ref=dt_col,
        )

    # Pick strongest correlated numeric pair for Scatter (+ color group if clean)
    cat_for_group = [
        c
        for c, k, _, u in resolved
        if k in ("categorical", "boolean", "ordinal") and 2 <= u <= 8
    ]
    if len(numeric_cols) >= 2 and df.height >= 3:
        best_pair: tuple[str, str] | None = None
        best_abs_r = -1.0
        candidates = numeric_cols[:8]
        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                ca, cb = candidates[i], candidates[j]
                pair_df = df.select(
                    [
                        pl.col(ca).cast(pl.Float64, strict=False).alias("_a"),
                        pl.col(cb).cast(pl.Float64, strict=False).alias("_b"),
                    ]
                ).drop_nulls()
                if pair_df.height < 3:
                    continue
                sa = float(pair_df["_a"].std() or 0.0)
                sb = float(pair_df["_b"].std() or 0.0)
                if sa <= 1e-12 or sb <= 1e-12:
                    continue
                r_raw = pair_df.select(pl.corr("_a", "_b", method="pearson")).item()
                if r_raw is not None and math.isfinite(float(r_raw)):
                    abs_r = abs(float(r_raw))
                    if abs_r > best_abs_r:
                        best_abs_r = abs_r
                        best_pair = (ca, cb)

        if best_pair is None:
            best_pair = (candidates[0], candidates[1])
        scatter_cols = (
            [best_pair[0], best_pair[1], cat_for_group[0]]
            if cat_for_group
            else [best_pair[0], best_pair[1]]
        )
        _append_chart(
            section="relationships",
            kind="scatter",
            cols=scatter_cols,
            span=1,
        )

    # Grouped BoxPlot (primary numeric vs cleanest group)
    box_groups = [
        c
        for c, k, _, u in resolved
        if k in ("categorical", "ordinal", "boolean") and 2 <= u <= 10
    ]
    if primary_num and box_groups:
        _append_chart(
            section="relationships",
            kind="boxplot",
            cols=[primary_num, box_groups[0]],
            span=1,
        )

    # Crosstab Heatmap (top 2 categorical/boolean/ordinal dims)
    crosstab_dims = [
        c
        for c, k, s, u in resolved
        if (k in ("categorical", "ordinal", "boolean") or (k == "geo" and s != "coordinate"))
        and 2 <= u <= 12
    ]
    if len(crosstab_dims) >= 2:
        ct_cols = (
            [crosstab_dims[0], crosstab_dims[1], primary_num]
            if primary_num
            else [crosstab_dims[0], crosstab_dims[1]]
        )
        _append_chart(
            section="relationships",
            kind="heatmap",
            cols=ct_cols,
            span=1,
        )

    # Treemap hierarchy
    tree_dims = [
        c
        for c, k, s, u in resolved
        if (k == "categorical" or (k == "geo" and s != "coordinate"))
        and 2 <= u <= 30
    ]
    if tree_dims:
        tree_cols = [*tree_dims[:2], *([primary_num] if primary_num else [])]
        _append_chart(
            section="relationships",
            kind="treemap",
            cols=tree_cols,
            span=1,
        )

    # 3. PER-COLUMN DISTRIBUTIONS (skip ID & free_text; cap at 12 columns for speed)
    dist_candidates = [
        (c, k)
        for c, k, s, u in resolved
        if u > 0
        and k in ("numeric", "categorical", "boolean", "geo", "ordinal")
        and not (k == "geo" and s == "coordinate")
    ]
    for col_name, col_kind in dist_candidates[:12]:
        if col_kind == "numeric":
            _append_chart(
                section="distributions",
                kind="histogram",
                cols=[col_name],
                span=1,
                col_ref=col_name,
            )
            _append_chart(
                section="distributions",
                kind="qqplot",
                cols=[col_name],
                span=1,
                col_ref=col_name,
            )
        elif col_kind == "boolean":
            _append_chart(
                section="distributions",
                kind="donut",
                cols=[col_name],
                span=1,
                col_ref=col_name,
            )
        else:
            _append_chart(
                section="distributions",
                kind="bar",
                cols=[col_name],
                span=1,
                col_ref=col_name,
            )

    return {
        "generatedAt": dt.datetime.now(dt.UTC).isoformat(),
        "totalCharts": len(items),
        "totalColumnsCovered": len(covered_cols),
        "datasetCols": df.width,
        "items": items,
    }
