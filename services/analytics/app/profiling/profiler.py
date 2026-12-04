from __future__ import annotations

import math
from typing import Any

import polars as pl

from app.contracts.models import (
    ColumnProfile,
    ColumnSemanticType,
    ColumnSparkline,
    ColumnSubType,
    DatasetProfile,
    ProfileWarning,
    SparklineBar,
    SparklineBarItem,
    SparklineHistogram,
    SparklineTimeseries,
    SuggestedPack,
    TimeRange,
)
from app.typing.detector import detect_column_semantics, detect_dataset_kind


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        return round(f, 4) if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _numeric_sparkline(non_null: pl.Series, bins: int = 20) -> SparklineHistogram | None:
    if non_null.len() == 0:
        return None
    floats = non_null.cast(pl.Float64, strict=False).drop_nulls()
    if floats.len() == 0:
        return None
    lo = float(floats.min())  # type: ignore[arg-type]
    hi = float(floats.max())  # type: ignore[arg-type]
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return None
    if lo == hi:
        return SparklineHistogram(counts=[int(floats.len())])

    n_bins = min(bins, max(4, int(floats.n_unique())))
    span = hi - lo
    counts = [0] * n_bins
    for v in floats.to_list():
        if v is None:
            continue
        idx = int((float(v) - lo) / span * n_bins)
        if idx >= n_bins:
            idx = n_bins - 1
        elif idx < 0:
            idx = 0
        counts[idx] += 1
    return SparklineHistogram(counts=counts)


def _datetime_sparkline(non_null: pl.Series, buckets: int = 24) -> SparklineTimeseries | None:
    dt_series: pl.Series
    if non_null.dtype in (pl.Datetime, pl.Date):
        dt_series = non_null.cast(pl.Datetime)
    else:
        dt_series = non_null.cast(pl.Utf8).str.to_datetime(strict=False)
    epochs = dt_series.dt.epoch("ms").drop_nulls()
    if epochs.len() == 0:
        return None
    lo = int(epochs.min())  # type: ignore[arg-type]
    hi = int(epochs.max())  # type: ignore[arg-type]
    if lo == hi:
        return SparklineTimeseries(points=[int(epochs.len())])

    n_buckets = min(buckets, max(4, epochs.len()))
    span = hi - lo
    pts = [0] * n_buckets
    for v in epochs.to_list():
        if v is None:
            continue
        idx = int((int(v) - lo) / span * n_buckets)
        if idx >= n_buckets:
            idx = n_buckets - 1
        pts[idx] += 1
    return SparklineTimeseries(points=pts)


def _suggest_domain_packs(
    column_types: dict[str, ColumnSemanticType],
) -> list[SuggestedPack]:
    names_lower = {n.lower() for n in column_types}
    types_list = list(column_types.values())

    suggestions: list[SuggestedPack] = []

    retail_hits = sum(
        1
        for kw in (
            "order",
            "product",
            "amount",
            "price",
            "revenue",
            "qty",
            "quantity",
            "customer",
            "sales",
        )
        if any(kw in n for n in names_lower)
    )
    if retail_hits >= 2:
        suggestions.append(
            SuggestedPack(pack="retail", score=min(0.95, round(0.45 + retail_hits * 0.12, 2)))
        )

    ordinal_count = types_list.count("ordinal")
    if ordinal_count >= 2 or any(
        "survey" in n or "question" in n or "q1" in n for n in names_lower
    ):
        score = min(0.95, round(0.5 + ordinal_count * 0.1, 2))
        suggestions.append(SuggestedPack(pack="survey", score=score))

    if "datetime" in types_list and "numeric" in types_list:
        ts_bonus = (
            0.2
            if any(
                kw in n
                for n in names_lower
                for kw in ("open", "close", "high", "low", "volume", "price")
            )
            else 0.0
        )
        suggestions.append(SuggestedPack(pack="timeseries", score=min(0.95, round(0.6 + ts_bonus, 2))))

    suggestions.sort(key=lambda s: s.score, reverse=True)
    return suggestions


def profile_dataframe(df: pl.DataFrame, size_bytes: int | None = None) -> DatasetProfile:
    rows, cols = df.shape
    column_profiles: list[ColumnProfile] = []
    column_types: dict[str, ColumnSemanticType] = {}
    column_sub_types: dict[str, ColumnSubType] = {}
    warnings: list[ProfileWarning] = []
    time_range: TimeRange | None = None

    for col_name in df.columns:
        series = df[col_name]
        sem_type, sub_type, unit = detect_column_semantics(series)
        column_types[col_name] = sem_type
        column_sub_types[col_name] = sub_type

        null_count = series.null_count()
        missing_ratio = round(null_count / rows, 4) if rows > 0 else 0.0
        non_null = series.drop_nulls()
        n_non_null = non_null.len()
        n_unique = non_null.n_unique() if n_non_null > 0 else 0
        unique_ratio = round(n_unique / n_non_null, 4) if n_non_null > 0 else 0.0

        col_min: str | float | int | None = None
        col_max: str | float | int | None = None
        stats: dict[str, float | int | str | None] | None = None
        outliers: int | None = None
        top: list[tuple[str, int]] | None = None
        sparkline: ColumnSparkline | None = None

        if n_non_null > 0:
            if sem_type == "numeric" and series.dtype.is_numeric():
                mean_v = _safe_float(non_null.mean())
                std_v = _safe_float(non_null.std())
                q25 = _safe_float(non_null.quantile(0.25))
                p50 = _safe_float(non_null.quantile(0.50))
                q75 = _safe_float(non_null.quantile(0.75))
                p95 = _safe_float(non_null.quantile(0.95))
                col_min = _safe_float(non_null.min())
                col_max = _safe_float(non_null.max())
                stats = {"mean": mean_v, "std": std_v, "p50": p50, "p95": p95}
                sparkline = _numeric_sparkline(non_null)

                if q25 is not None and q75 is not None:
                    iqr = q75 - q25
                    if iqr > 0:
                        lo = q25 - 1.5 * iqr
                        hi = q75 + 1.5 * iqr
                        outlier_count = int(((non_null < lo) | (non_null > hi)).sum())
                        outliers = outlier_count
                        if outlier_count > 0:
                            warnings.append(
                                ProfileWarning(
                                    code="outliers_detected",
                                    column=col_name,
                                    count=outlier_count,
                                    message=f"Phát hiện {outlier_count} giá trị ngoại lệ (IQR) ở cột '{col_name}'.",
                                )
                            )
            elif sem_type == "datetime":
                col_min = str(non_null.min())
                col_max = str(non_null.max())
                sparkline = _datetime_sparkline(non_null)
                if time_range is None:
                    time_range = TimeRange(column=col_name, min=col_min, max=col_max)
            elif sem_type in ("categorical", "ordinal", "boolean", "geo"):
                vc = non_null.cast(pl.Utf8).value_counts(sort=True).head(5)
                val_col, cnt_col = vc.columns[0], vc.columns[1]
                top = [
                    (str(row[0]), int(row[1]))
                    for row in vc.select([val_col, cnt_col]).iter_rows()
                ]
                sparkline = SparklineBar(
                    bars=[
                        SparklineBarItem(
                            label=label,
                            count=cnt,
                            ratio=round(cnt / n_non_null, 4),
                        )
                        for label, cnt in top
                    ]
                )

        if missing_ratio >= 0.2:
            warnings.append(
                ProfileWarning(
                    code="high_missing",
                    column=col_name,
                    ratio=missing_ratio,
                    message=f"Cột '{col_name}' thiếu {round(missing_ratio * 100, 1)}% dữ liệu.",
                )
            )
        if n_non_null > 0 and n_unique <= 1 and rows > 1:
            warnings.append(
                ProfileWarning(
                    code="constant_column",
                    column=col_name,
                    message=f"Cột '{col_name}' chỉ có 1 giá trị hằng số.",
                )
            )
        if sem_type == "id":
            warnings.append(
                ProfileWarning(
                    code="suspected_id",
                    column=col_name,
                    ratio=unique_ratio,
                    message=f"Cột '{col_name}' được nhận diện là mã định danh (ID), sẽ loại khỏi biểu đồ phân phối.",
                )
            )

        column_profiles.append(
            ColumnProfile(
                name=col_name,
                type=sem_type,
                sub_type=sub_type,
                unit=unit,
                missing=missing_ratio,
                unique=n_unique,
                unique_ratio=unique_ratio,
                min=col_min,
                max=col_max,
                stats=stats,
                outliers=outliers,
                top=top,
                sparkline=sparkline,
            )
        )

    if rows > 0:
        dup_count = int(df.is_duplicated().sum())
        if dup_count > 0:
            warnings.append(
                ProfileWarning(
                    code="duplicate_rows",
                    count=dup_count,
                    ratio=round(dup_count / rows, 4),
                    message=f"Phát hiện {dup_count} dòng bị trùng lặp.",
                )
            )

    dataset_kind = detect_dataset_kind(
        column_types,
        df=df,
        column_sub_types=column_sub_types,
    )
    suggested_packs = _suggest_domain_packs(column_types)

    return DatasetProfile(
        dataset_kind=dataset_kind,
        rows=rows,
        cols=cols,
        size_bytes=size_bytes,
        time_range=time_range,
        columns=column_profiles,
        warnings=warnings,
        suggested_packs=suggested_packs,
    )
