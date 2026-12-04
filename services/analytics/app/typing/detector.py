from __future__ import annotations

import re

import polars as pl

from app.contracts.models import ColumnSemanticType, ColumnSubType, DatasetKind

_ID_NAME_RE = re.compile(r"(^|_)(id|uuid|guid|code|ma|sku|key)$", re.IGNORECASE)
_COORD_NAME_RE = re.compile(r"(^|_)(lat|lon|lng|latitude|longitude|vi_do|kinh_do)$", re.IGNORECASE)
_ADMIN_GEO_NAME_RE = re.compile(
    r"(^|_)(province|city|district|ward|region|country|state|tinh|thanh_pho|quan|huyen|phuong|xa)$",
    re.IGNORECASE,
)
_CURRENCY_NAME_RE = re.compile(
    r"(^|_)(amount|price|revenue|sales|cost|fee|total|subtotal|salary|budget|spend|income|profit|doanh_thu|gia|tien|chi_phi|thanh_tien|vnd|usd)($|_)",
    re.IGNORECASE,
)
_PERCENT_NAME_RE = re.compile(
    r"(^|_)(pct|percent|percentage|rate|ratio|margin|discount|conversion|share|ty_le|phan_tram|chiet_khau)($|_)",
    re.IGNORECASE,
)
_DURATION_NAME_RE = re.compile(
    r"(^|_)(duration|elapsed|latency|tenure|lead_time|response_time|time_spent|thoi_luong|seconds|sec|minutes|mins|min|hours|days)($|_)",
    re.IGNORECASE,
)
_ORDINAL_NAME_RE = re.compile(
    r"(rating|score|likert|rank|level|grade|priority|satisfaction|muc_do|danh_gia|hai_long)",
    re.IGNORECASE,
)
_BOOL_VALUES = {
    "true",
    "false",
    "yes",
    "no",
    "y",
    "n",
    "0",
    "1",
    "co",
    "khong",
    "có",
    "không",
}
_ORDINAL_TEXT_SETS = [
    {"low", "medium", "high"},
    {"very low", "low", "medium", "high", "very high"},
    {"s", "m", "l", "xl"},
    {"thap", "trung binh", "cao"},
    {"thấp", "vừa", "cao"},
    {"thấp", "trung bình", "cao"},
]
_ISO_DATE_ONLY_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$")
_TIME_ONLY_RE = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$")
_ISO_DATETIME_RE = re.compile(
    r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$"
)


def _infer_currency_unit(name: str) -> str:
    lower = name.lower()
    if "usd" in lower or "dollar" in lower:
        return "USD"
    if "eur" in lower:
        return "EUR"
    return "VND"


def _infer_duration_unit(name: str) -> str:
    lower = name.lower()
    if "ms" in lower or "milli" in lower:
        return "ms"
    if "min" in lower or "phut" in lower:
        return "min"
    if "hour" in lower or "gio" in lower:
        return "h"
    if "day" in lower or "ngay" in lower:
        return "d"
    return "s"


def detect_column_semantics(
    series: pl.Series,
) -> tuple[ColumnSemanticType, ColumnSubType, str | None]:
    name = series.name.strip()
    dtype = series.dtype
    non_null = series.drop_nulls()
    n_non_null = non_null.len()

    if n_non_null == 0:
        return ("text", "free_text", None)

    n_unique = non_null.n_unique()
    unique_ratio = n_unique / n_non_null

    # 1. Native Boolean
    if dtype == pl.Boolean:
        return ("boolean", "binary", None)

    # 2. Native Date / Time / Datetime
    if dtype == pl.Date:
        return ("datetime", "date", None)
    if dtype == pl.Time:
        return ("datetime", "time", None)
    if dtype == pl.Datetime:
        has_time = int(
            (
                (non_null.dt.hour() != 0)
                | (non_null.dt.minute() != 0)
                | (non_null.dt.second() != 0)
            ).sum()
        )
        return ("datetime", "datetime" if has_time > 0 else "date", None)

    # 3. Coordinate & Admin Geo by column name
    if _COORD_NAME_RE.search(name) and dtype.is_numeric():
        min_v = float(non_null.min())  # type: ignore[arg-type]
        max_v = float(non_null.max())  # type: ignore[arg-type]
        if -180.0 <= min_v and max_v <= 180.0:
            return ("geo", "coordinate", "deg")

    if _ADMIN_GEO_NAME_RE.search(name):
        return ("geo", "admin_area", None)

    # 4. Numeric columns (with 5 rich subtypes)
    if dtype.is_numeric():
        if _ID_NAME_RE.search(name) and unique_ratio >= 0.95 and n_non_null >= 5:
            return ("id", "identifier", None)

        unique_vals = set(non_null.unique().head(10).to_list())
        if unique_vals.issubset({0, 1}) and n_unique <= 2:
            return ("boolean", "binary", None)

        if dtype.is_integer() and 2 < n_unique <= 7:
            min_i = int(non_null.min())  # type: ignore[arg-type]
            max_i = int(non_null.max())  # type: ignore[arg-type]
            if (1 <= min_i and max_i <= 7) and (_ORDINAL_NAME_RE.search(name) or max_i <= 5):
                return ("ordinal", "likert", None)

        if _PERCENT_NAME_RE.search(name):
            return ("numeric", "percentage", "%")
        if _DURATION_NAME_RE.search(name):
            return ("numeric", "duration", _infer_duration_unit(name))
        if _CURRENCY_NAME_RE.search(name):
            return ("numeric", "currency", _infer_currency_unit(name))

        return ("numeric", "integer" if dtype.is_integer() else "float", None)

    # 5. String / Object columns
    str_vals = non_null.cast(pl.Utf8).str.strip_chars()
    sample = str_vals.head(200).to_list()
    lower_unique = {v.lower() for v in str_vals.unique().head(50).to_list() if v is not None}

    if 1 <= n_unique <= 2 and lower_unique.issubset(_BOOL_VALUES):
        return ("boolean", "binary", None)

    if sample:
        n_s = len(sample)
        date_only_hits = sum(1 for v in sample if isinstance(v, str) and _ISO_DATE_ONLY_RE.match(v))
        dt_hits = sum(1 for v in sample if isinstance(v, str) and _ISO_DATETIME_RE.match(v))
        time_hits = sum(1 for v in sample if isinstance(v, str) and _TIME_ONLY_RE.match(v))

        if date_only_hits / n_s >= 0.8:
            return ("datetime", "date", None)
        if (date_only_hits + dt_hits) / n_s >= 0.8:
            return ("datetime", "datetime", None)
        if time_hits / n_s >= 0.8:
            return ("datetime", "time", None)

    for ordinal_set in _ORDINAL_TEXT_SETS:
        if lower_unique and lower_unique.issubset(ordinal_set):
            return ("ordinal", "level", None)

    if _ID_NAME_RE.search(name) and unique_ratio >= 0.85 and n_non_null >= 5:
        return ("id", "identifier", None)

    if unique_ratio == 1.0 and n_non_null >= 20:
        avg_len = sum(len(v) for v in sample if isinstance(v, str)) / max(1, len(sample))
        if avg_len <= 36 and not any(" " in v for v in sample[:20] if isinstance(v, str)):
            return ("id", "identifier", None)

    avg_len = sum(len(v) for v in sample if isinstance(v, str)) / max(1, len(sample))
    if n_unique <= 30 or (unique_ratio <= 0.2 and avg_len <= 40):
        return ("categorical", "nominal", None)

    return ("text", "free_text", None)


def detect_column_type(series: pl.Series) -> ColumnSemanticType:
    sem_type, _, _ = detect_column_semantics(series)
    return sem_type


def detect_dataset_kind(
    column_types: dict[str, ColumnSemanticType],
    df: pl.DataFrame | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> DatasetKind:
    counts: dict[str, int] = {}
    for col_type in column_types.values():
        counts[col_type] = counts.get(col_type, 0) + 1

    sub_counts: dict[str, int] = {}
    for st in (column_sub_types or {}).values():
        sub_counts[st] = sub_counts.get(st, 0) + 1

    # 1. Survey: Likert / ordinal-heavy datasets
    if counts.get("ordinal", 0) >= 3 or sub_counts.get("likert", 0) >= 2:
        return "survey"

    # 2. Geo dataset: coordinate pairs (lat+lon) or multiple geographic columns
    if sub_counts.get("coordinate", 0) >= 2 or counts.get("geo", 0) >= 2:
        return "geo"

    # 3. Text corpus: free_text dominates non-ID columns
    non_id_total = max(1, len(column_types) - counts.get("id", 0))
    if counts.get("text", 0) > non_id_total / 2:
        return "text"

    # 4. Time series vs Event log when temporal axis exists
    if counts.get("datetime", 0) >= 1:
        has_id = counts.get("id", 0) >= 1
        cat_count = counts.get("categorical", 0)
        # Event log: transaction/activity records with ID or multiple categorical dimensions
        if has_id and cat_count >= 1:
            return "event_log"
        if cat_count >= 2:
            if df is not None and df.height >= 4:
                dt_col = next(c for c, t in column_types.items() if t == "datetime")
                dt_unique_ratio = df[dt_col].drop_nulls().n_unique() / max(1, df.height)
                if dt_unique_ratio < 0.85:
                    return "event_log"
            return "event_log"
        if counts.get("numeric", 0) >= 1:
            return "timeseries"
        return "event_log"

    # 5. Standard tabular dataset
    return "tabular"
