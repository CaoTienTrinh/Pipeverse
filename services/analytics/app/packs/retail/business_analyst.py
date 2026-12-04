from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any

import polars as pl

from app.charts.builder import build_chart_payload
from app.contracts.models import (
    BusinessColumnMapping,
    ChartOptions,
    ColumnSemanticType,
    ColumnSubType,
)
from app.typing.detector import detect_column_semantics, detect_dataset_kind

_REV_RE = re.compile(
    r"(^|_)(revenue|amount|total|sales|subtotal|price|spend|doanh_thu|thanh_tien|so_tien|gia)($|_)",
    re.IGNORECASE,
)
_TIME_RE = re.compile(
    r"(^|_)(order_time|created_at|timestamp|order_date|date|time|ngay|thoi_gian)($|_)",
    re.IGNORECASE,
)
_PROD_RE = re.compile(
    r"(^|_)(product|item|sku_name|category|service|brand|menu|san_pham|mat_hang|danh_muc|mon)($|_)",
    re.IGNORECASE,
)
_CUST_RE = re.compile(
    r"(^|_)(customer|client|buyer|user|member|account|phone|email|khach|khach_hang|nguoi_mua|sdt)($|_)",
    re.IGNORECASE,
)
_QTY_RE = re.compile(
    r"(^|_)(qty|quantity|units|count|so_luong|sl)($|_)",
    re.IGNORECASE,
)

_WEEKDAY_VI = {
    1: "Thứ Hai",
    2: "Thứ Ba",
    3: "Thứ Tư",
    4: "Thứ Năm",
    5: "Thứ Sáu",
    6: "Thứ Bảy",
    7: "Chủ Nhật",
}


def _round_num(val: Any, digits: int = 2) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def _fmt_vi_money(val: float, unit: str | None) -> str:
    formatted = f"{val:,.0f}" if abs(val) >= 100 else f"{val:,.2f}"
    return f"{formatted} {unit}".strip() if unit else formatted


def infer_business_column_mapping(
    df: pl.DataFrame,
    column_types: dict[str, ColumnSemanticType],
    column_sub_types: dict[str, ColumnSubType],
) -> BusinessColumnMapping:
    cols = df.columns

    # 1. Revenue column
    rev_col: str | None = next(
        (c for c in cols if column_types.get(c) == "numeric" and column_sub_types.get(c) == "currency"),
        None,
    )
    if rev_col is None:
        rev_col = next(
            (c for c in cols if column_types.get(c) == "numeric" and _REV_RE.search(c)),
            None,
        )
    if rev_col is None:
        rev_col = next(
            (
                c
                for c in cols
                if column_types.get(c) == "numeric"
                and column_sub_types.get(c) not in ("percentage", "duration")
            ),
            None,
        )

    # 2. Time column
    time_col: str | None = next(
        (c for c in cols if column_types.get(c) == "datetime" and _TIME_RE.search(c)),
        None,
    )
    if time_col is None:
        time_col = next((c for c in cols if column_types.get(c) == "datetime"), None)

    # 3. Customer column (check before product so customer_name/customer_id isn't picked as product)
    cust_col: str | None = next(
        (
            c
            for c in cols
            if column_types.get(c) in ("id", "categorical", "text") and _CUST_RE.search(c)
        ),
        None,
    )

    # 4. Product / Category column
    prod_col: str | None = next(
        (
            c
            for c in cols
            if c != cust_col
            and column_types.get(c) in ("categorical", "ordinal", "text")
            and _PROD_RE.search(c)
        ),
        None,
    )
    if prod_col is None:
        prod_col = next(
            (c for c in cols if c != cust_col and column_types.get(c) == "categorical"),
            None,
        )

    # 5. Quantity column
    qty_col: str | None = next(
        (
            c
            for c in cols
            if c != rev_col and column_types.get(c) == "numeric" and _QTY_RE.search(c)
        ),
        None,
    )

    return BusinessColumnMapping(
        revenueColumn=rev_col,
        timeColumn=time_col,
        productColumn=prod_col,
        customerColumn=cust_col,
        quantityColumn=qty_col,
    )


def run_business_analysis(
    df: pl.DataFrame,
    *,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
    mapping_override: BusinessColumnMapping | None = None,
) -> dict[str, Any]:
    resolved_types: dict[str, ColumnSemanticType] = {}
    resolved_subs: dict[str, ColumnSubType] = {}
    units: dict[str, str | None] = {}

    for col in df.columns:
        sem_t, sub_t, unit = detect_column_semantics(df[col])
        resolved_types[col] = (column_types or {}).get(col, sem_t)
        resolved_subs[col] = (column_sub_types or {}).get(col, sub_t)
        units[col] = unit

    dataset_kind = detect_dataset_kind(resolved_types, df=df, column_sub_types=resolved_subs)
    inferred = infer_business_column_mapping(df, resolved_types, resolved_subs)

    def _pick(override_val: str | None, default_val: str | None) -> str | None:
        if override_val == "__none__":
            return None
        if override_val and override_val in df.columns:
            return override_val
        return default_val if default_val in df.columns else None

    ov = mapping_override or BusinessColumnMapping()
    applied = BusinessColumnMapping(
        revenueColumn=_pick(ov.revenueColumn, inferred.revenueColumn),
        timeColumn=_pick(ov.timeColumn, inferred.timeColumn),
        productColumn=_pick(ov.productColumn, inferred.productColumn),
        customerColumn=_pick(ov.customerColumn, inferred.customerColumn),
        quantityColumn=_pick(ov.quantityColumn, inferred.quantityColumn),
    )

    total_orders = df.height
    rev_col = applied.revenueColumn
    time_col = applied.timeColumn
    prod_col = applied.productColumn
    cust_col = applied.customerColumn

    currency_unit = (
        units.get(rev_col) or ("VND" if rev_col and resolved_subs.get(rev_col) == "currency" else None)
        if rev_col
        else None
    )

    total_revenue: float | None = None
    avg_order_value: float | None = None
    if rev_col:
        rev_series = df[rev_col].cast(pl.Float64, strict=False).drop_nulls()
        if rev_series.len() > 0:
            total_revenue = _round_num(rev_series.sum())
            avg_order_value = _round_num(total_revenue / rev_series.len())

    unique_customers: int | None = None
    if cust_col:
        unique_customers = int(df[cust_col].drop_nulls().n_unique())

    # Parse datetime series once if time_col exists
    parsed_dt_series: pl.Series | None = None
    if time_col:
        raw_t = df[time_col]
        if raw_t.dtype in (pl.Datetime, pl.Date):
            parsed_dt_series = raw_t.cast(pl.Datetime)
        else:
            parsed_dt_series = raw_t.cast(pl.Utf8).str.to_datetime(strict=False)

    # Period-over-period growth (2nd half vs 1st half ordered by time)
    period_growth_pct: float | None = None
    if parsed_dt_series is not None and rev_col:
        t_rev = (
            pl.DataFrame(
                {
                    "_t": parsed_dt_series,
                    "_r": df[rev_col].cast(pl.Float64, strict=False),
                }
            )
            .drop_nulls()
            .sort("_t")
        )
        if t_rev.height >= 4:
            mid = t_rev.height // 2
            first_half = float(t_rev["_r"].head(mid).sum())
            second_half = float(t_rev["_r"].slice(mid).sum())
            if abs(first_half) > 1e-9:
                period_growth_pct = _round_num((second_half - first_half) / abs(first_half) * 100.0, 1)

    insights: list[str] = []
    if total_revenue is not None and avg_order_value is not None:
        insights.append(
            f"Tổng giá trị ghi nhận đạt {_fmt_vi_money(total_revenue, currency_unit)} qua {total_orders:,} bản ghi (trung bình {_fmt_vi_money(avg_order_value, currency_unit)}/đơn)."
        )
    if period_growth_pct is not None:
        trend_word = "tăng" if period_growth_pct >= 0 else "giảm"
        insights.append(
            f"Nửa kỳ gần đây {trend_word} {abs(period_growth_pct):.1f}% doanh thu so với nửa kỳ trước."
        )

    # Top Products & Pareto 80/20
    top_products_block: dict[str, Any] | None = None
    if prod_col:
        if rev_col:
            prod_df = (
                df.select(
                    [
                        pl.col(prod_col).cast(pl.Utf8).fill_null("(Chưa phân loại)").alias("name"),
                        pl.col(rev_col).cast(pl.Float64, strict=False).fill_null(0.0).alias("rev"),
                    ]
                )
                .group_by("name")
                .agg([pl.col("rev").sum().alias("revenue"), pl.len().alias("orders")])
                .sort("revenue", descending=True)
            )
        else:
            prod_df = (
                df.select(
                    [pl.col(prod_col).cast(pl.Utf8).fill_null("(Chưa phân loại)").alias("name")]
                )
                .group_by("name")
                .agg([pl.len().cast(pl.Float64).alias("revenue"), pl.len().alias("orders")])
                .sort("revenue", descending=True)
            )

        total_prod_count = prod_df.height
        grand_total = float(prod_df["revenue"].sum()) or 1.0
        cum = 0.0
        pareto_count = 0
        pareto_reached = False
        pareto_items: list[dict[str, Any]] = []

        for row in prod_df.iter_rows(named=True):
            rev_v = float(row["revenue"])
            share = rev_v / grand_total
            cum += share
            if not pareto_reached:
                pareto_count += 1
                if cum >= 0.8:
                    pareto_reached = True
            if len(pareto_items) < 10:
                pareto_items.append(
                    {
                        "name": str(row["name"]),
                        "revenue": _round_num(rev_v),
                        "orders": int(row["orders"]),
                        "share": round(share, 4),
                        "cumulativeShare": round(min(1.0, cum), 4),
                    }
                )

        prod_chart_cols = [prod_col, rev_col] if rev_col else [prod_col]
        bar_chart = build_chart_payload(
            df,
            kind="bar",
            columns=prod_chart_cols,
            column_types=resolved_types,
            options=ChartOptions(topN=10),
        )
        treemap_chart = build_chart_payload(
            df,
            kind="treemap",
            columns=prod_chart_cols,
            column_types=resolved_types,
            options=ChartOptions(topN=12),
        )

        if pareto_items:
            lead = pareto_items[0]
            insights.append(
                f"Nhóm/sản phẩm dẫn đầu là '{lead['name']}' (chiếm {lead['share'] * 100:.1f}% tổng đóng góp); chỉ cần {pareto_count}/{total_prod_count} mặt hàng đầu đã tạo ra ≥80% quy mô (Pareto)."
            )

        top_products_block = {
            "pareto80Count": pareto_count,
            "totalProducts": total_prod_count,
            "items": pareto_items,
            "chart": bar_chart.model_dump(),
            "treemapChart": treemap_chart.model_dump(),
        }

    # Time Rhythm (Weekday & Peak Hour + TimeSeries Chart)
    time_rhythm_block: dict[str, Any] | None = None
    if time_col and parsed_dt_series is not None:
        t_work = pl.DataFrame(
            {
                "_t": parsed_dt_series,
                "_rev": df[rev_col].cast(pl.Float64, strict=False).fill_null(0.0)
                if rev_col
                else pl.Series("_rev", [1.0] * df.height),
            }
        ).drop_nulls(["_t"])

        if t_work.height > 0:
            wd_agg = (
                t_work.with_columns(pl.col("_t").dt.weekday().alias("wd"))
                .group_by("wd")
                .agg([pl.col("_rev").sum().alias("revenue"), pl.len().alias("orders")])
                .sort("wd")
            )
            weekday_breakdown = [
                {
                    "weekday": _WEEKDAY_VI.get(int(r["wd"]), f"Ngày {r['wd']}"),
                    "revenue": _round_num(r["revenue"]),
                    "orders": int(r["orders"]),
                }
                for r in wd_agg.iter_rows(named=True)
            ]
            best_wd_row = max(weekday_breakdown, key=lambda x: x["revenue"], default=None)
            best_weekday = best_wd_row["weekday"] if best_wd_row else None

            peak_hour: int | None = None
            has_hours = int((t_work["_t"].dt.hour() != 0).sum()) > 0
            if has_hours:
                hr_agg = (
                    t_work.with_columns(pl.col("_t").dt.hour().alias("hr"))
                    .group_by("hr")
                    .agg(pl.col("_rev").sum().alias("revenue"))
                    .sort("revenue", descending=True)
                )
                if hr_agg.height > 0:
                    peak_hour = int(hr_agg["hr"][0])

            ts_cols = [time_col, rev_col] if rev_col else [time_col]
            ts_chart = build_chart_payload(
                df,
                kind="timeseries",
                columns=ts_cols,
                column_types=resolved_types,
                options=ChartOptions(),
            )

            best_pt = max(
                (p for p in ts_chart.data["points"] if p.get("value") is not None),
                key=lambda p: float(p["value"]),
                default=None,
            )
            best_period = str(best_pt["t"])[:10] if best_pt else None

            if best_weekday:
                hr_note = f", khung giờ cao điểm lúc {peak_hour}:00" if peak_hour is not None else ""
                insights.append(f"Ngày bán sôi động nhất trong tuần là {best_weekday}{hr_note}.")

            time_rhythm_block = {
                "bestWeekday": best_weekday,
                "peakHour": peak_hour,
                "bestPeriod": best_period,
                "weekdayBreakdown": weekday_breakdown,
                "chart": ts_chart.model_dump(),
            }

    # Customer RFM Segmentation
    customer_rfm_block: dict[str, Any] | None = None
    if cust_col and rev_col:
        rfm_base = pl.DataFrame(
            {
                "_cid": df[cust_col].cast(pl.Utf8),
                "_rev": df[rev_col].cast(pl.Float64, strict=False).fill_null(0.0),
                "_t": parsed_dt_series
                if parsed_dt_series is not None
                else pl.Series("_t", [dt.datetime(2026, 1, 1)] * df.height),
            }
        ).drop_nulls(["_cid"])

        if rfm_base.height > 0:
            max_date: dt.datetime = (
                rfm_base["_t"].drop_nulls().max()  # type: ignore[assignment]
                if rfm_base["_t"].drop_nulls().len() > 0
                else dt.datetime(2026, 1, 1)
            )
            cust_agg = rfm_base.group_by("_cid").agg(
                [
                    pl.len().alias("orders"),
                    pl.col("_rev").sum().alias("spend"),
                    pl.col("_t").max().alias("last_dt"),
                ]
            )
            n_cust = cust_agg.height
            spend_p75 = float(cust_agg["spend"].quantile(0.75) or 0.0)

            rows_rfm: list[dict[str, Any]] = []
            for r in cust_agg.iter_rows(named=True):
                last_dt = r["last_dt"] or max_date
                recency_days = max(0, int((max_date - last_dt).total_seconds() // 86400))
                rows_rfm.append(
                    {
                        "customerId": str(r["_cid"]),
                        "orders": int(r["orders"]),
                        "totalSpend": _round_num(r["spend"]),
                        "lastSeenDays": recency_days,
                    }
                )

            recencies = sorted(x["lastSeenDays"] for x in rows_rfm)
            recency_cutoff = (
                max(7, recencies[int(len(recencies) * 0.65)])
                if parsed_dt_series is not None and any(r > 0 for r in recencies)
                else 999_999
            )

            seg_buckets: dict[str, list[dict[str, Any]]] = {
                "VIP / Chủ lực": [],
                "Trung thành": [],
                "Khách mới": [],
                "Nguy cơ rời bỏ": [],
            }
            for item in rows_rfm:
                if item["lastSeenDays"] >= recency_cutoff and recency_cutoff < 999_999:
                    seg_buckets["Nguy cơ rời bỏ"].append(item)
                elif item["totalSpend"] >= spend_p75 and item["orders"] >= 2:
                    seg_buckets["VIP / Chủ lực"].append(item)
                elif item["orders"] >= 2:
                    seg_buckets["Trung thành"].append(item)
                else:
                    seg_buckets["Khách mới"].append(item)

            segments_summary = [
                {
                    "segment": seg_name,
                    "count": len(items_list),
                    "share": round(len(items_list) / max(1, n_cust), 4),
                    "avgSpend": _round_num(
                        sum(x["totalSpend"] for x in items_list) / len(items_list)
                    )
                    if items_list
                    else 0.0,
                }
                for seg_name, items_list in seg_buckets.items()
                if len(items_list) > 0
            ]

            at_risk = sorted(
                seg_buckets["Nguy cơ rời bỏ"],
                key=lambda x: x["totalSpend"],
                reverse=True,
            )[:8]

            if at_risk:
                insights.append(
                    f"Phát hiện {len(seg_buckets['Nguy cơ rời bỏ'])} khách hàng có nguy cơ rời bỏ (lâu chưa quay lại) — nên ưu tiên gửi ưu đãi giữ chân nhóm chi tiêu cao."
                )

            segment_chart = {
                "type": "donut",
                "version": 1,
                "title": "Cơ cấu Phân khúc Khách hàng RFM",
                "subtitle": f"{n_cust} khách hàng duy nhất",
                "columns": [{"name": cust_col, "kind": "categorical", "unit": None}],
                "data": {
                    "slices": [
                        {
                            "label": seg["segment"],
                            "value": seg["count"],
                            "ratio": seg["share"],
                            "isOther": False,
                        }
                        for seg in segments_summary
                    ]
                },
                "stats": {
                    "count": n_cust,
                    "missing": 0,
                    "unique": len(segments_summary),
                    "totalValue": n_cust,
                    "metric": "count",
                },
                "meta": {"rowsUsed": n_cust, "sampled": False},
                "hints": None,
            }

            customer_rfm_block = {
                "segments": segments_summary,
                "atRiskCustomers": at_risk,
                "segmentChart": segment_chart,
            }

    return {
        "generatedAt": dt.datetime.now(dt.UTC).isoformat(),
        "datasetKind": dataset_kind,
        "appliedMapping": applied.model_dump(),
        "kpis": {
            "totalRevenue": total_revenue,
            "currencyUnit": currency_unit,
            "totalOrders": total_orders,
            "avgOrderValue": avg_order_value,
            "uniqueCustomers": unique_customers,
            "periodGrowthPct": period_growth_pct,
        },
        "insights": insights,
        "topProducts": top_products_block,
        "timeRhythm": time_rhythm_block,
        "customerRfm": customer_rfm_block,
    }
