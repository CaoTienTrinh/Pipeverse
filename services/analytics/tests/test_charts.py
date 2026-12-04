from __future__ import annotations

import json
from pathlib import Path

import polars as pl
from httpx import ASGITransport, AsyncClient

from app.charts.builder import build_chart_payload, build_visual_board
from app.contracts.models import ChartOptions
from app.core.config import Settings, get_settings
from app.core.security import (
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    HEADER_WORKSPACE_ID,
    sign_internal_request,
)
from app.core.storage import ObjectStorageClient
from app.main import create_app
from app.profiling.profiler import profile_dataframe


def test_sparklines_and_all_four_chart_builders() -> None:
    df = pl.DataFrame(
        {
            "order_time": [
                "2026-06-01 08:00:00",
                "2026-06-01 09:00:00",
                "2026-06-02 10:00:00",
                "2026-06-02 11:00:00",
                "2026-06-04 11:00:00",
                "2026-06-05 14:00:00",
                "2026-06-05 15:00:00",
                "2026-06-05 16:00:00",
            ],
            "product": ["Coffee", "Tea", "Coffee", "Milk", "Coffee", "Matcha", "Cocoa", "Coffee"],
            "amount": [40.0, 45.0, 42.0, 44.0, 50.0, 48.0, 46.0, 1500.0],
        }
    )

    profile = profile_dataframe(df)
    by_col = {c.name: c for c in profile.columns}
    assert by_col["amount"].sparkline is not None
    assert by_col["amount"].sparkline.kind == "histogram"
    assert by_col["product"].sparkline is not None
    assert by_col["product"].sparkline.kind == "bar"
    assert by_col["order_time"].sparkline is not None
    assert by_col["order_time"].sparkline.kind == "timeseries"

    # 1. Auto numeric -> histogram (with skew > 2 hint due to 500.0 outlier)
    hist = build_chart_payload(
        df,
        kind="auto",
        columns=["amount"],
        column_types={"amount": "numeric"},
        options=ChartOptions(),
    )
    assert hist.type == "histogram"
    assert len(hist.data["bins"]) >= 1
    assert hist.hints is not None and hist.hints.scale == "log"

    # 2. Grouped boxplot (numeric + categorical)
    box = build_chart_payload(
        df,
        kind="boxplot",
        columns=["amount", "product"],
        column_types={"amount": "numeric", "product": "categorical"},
        options=ChartOptions(),
    )
    assert box.type == "boxplot"
    assert box.stats["groupCount"] == 5

    # 3. Top-N bar with "Khác" grouping
    bar = build_chart_payload(
        df,
        kind="bar",
        columns=["product"],
        column_types={"product": "categorical"},
        options=ChartOptions(topN=3),
    )
    assert bar.type == "bar"
    assert bar.data["items"][-1]["isOther"] is True

    # 4. Timeseries with gap on 2026-06-03
    ts = build_chart_payload(
        df,
        kind="auto",
        columns=["order_time", "amount"],
        column_types={"order_time": "datetime", "amount": "numeric"},
        options=ChartOptions(resample="day"),
    )
    assert ts.type == "timeseries"
    assert any(pt["value"] is None for pt in ts.data["points"])


async def test_internal_charts_endpoint(tmp_path: Path) -> None:
    local_root = tmp_path / "storage"
    parquet_rel = "workspaces/ws_chart/parquet/ds1/v1.parquet"
    parquet_abs = local_root / parquet_rel
    parquet_abs.parent.mkdir(parents=True, exist_ok=True)

    pl.DataFrame({"price": [10, 20, 25, 30, 35, 40], "cat": ["A", "A", "B", "B", "C", "A"]}).write_parquet(
        parquet_abs
    )

    settings = Settings(storage_driver="local", local_storage_dir=str(local_root))
    app = create_app()
    app.state.storage_client = ObjectStorageClient(settings)

    payload = {
        "workspace_id": "ws_chart",
        "parquet_path": parquet_rel,
        "kind": "auto",
        "columns": ["price"],
        "column_types": {"price": "numeric"},
    }
    raw = json.dumps(payload).encode("utf-8")
    secret = get_settings().internal_service_secret.get_secret_value()
    ts, sig = sign_internal_request(secret, "POST", "/internal/charts", raw)
    headers = {
        "Content-Type": "application/json",
        HEADER_TIMESTAMP: ts,
        HEADER_SIGNATURE: sig,
        HEADER_WORKSPACE_ID: "ws_chart",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/internal/charts", content=raw, headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "histogram"
    assert body["version"] == 1

    # Dataset-wide correlation heatmap with columns=[]
    corr_payload = {
        "workspace_id": "ws_chart",
        "parquet_path": parquet_rel,
        "kind": "missing_matrix",
        "columns": [],
    }
    raw_mm = json.dumps(corr_payload).encode("utf-8")
    ts_mm, sig_mm = sign_internal_request(secret, "POST", "/internal/charts", raw_mm)
    headers_mm = {
        "Content-Type": "application/json",
        HEADER_TIMESTAMP: ts_mm,
        HEADER_SIGNATURE: sig_mm,
        HEADER_WORKSPACE_ID: "ws_chart",
    }
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp_mm = await client.post("/internal/charts", content=raw_mm, headers=headers_mm)
    assert resp_mm.status_code == 200
    assert resp_mm.json()["type"] == "missing_matrix"


def test_expanded_seven_d3_chart_builders() -> None:
    df = pl.DataFrame(
        {
            "revenue": [100.0, 140.0, 180.0, 220.0, 260.0, 310.0, 350.0, 400.0],
            "ad_spend": [10.0, 15.0, 18.0, 24.0, 27.0, 32.0, 36.0, 41.0],
            "category": ["Drink", "Drink", "Food", "Food", "Merch", "Drink", "Food", "Merch"],
            "sub_category": ["Coffee", "Tea", "Bread", "Cake", "Cup", "Coffee", "Bread", None],
            "is_member": [True, True, False, True, False, True, True, False],
            "satisfaction": [
                "Rất không đồng ý",
                "Không đồng ý",
                "Trung lập",
                "Đồng ý",
                "Rất đồng ý",
                "Đồng ý",
                "Rất đồng ý",
                None,
            ],
        }
    )

    # 1. Auto 2 numeric -> scatter with OLS regression & positive Pearson r
    scatter = build_chart_payload(
        df,
        kind="auto",
        columns=["ad_spend", "revenue", "category"],
        column_types={"ad_spend": "numeric", "revenue": "numeric", "category": "categorical"},
        options=ChartOptions(),
    )
    assert scatter.type == "scatter"
    assert scatter.stats["pearsonR"] > 0.98
    assert scatter.data["regression"] is not None
    assert scatter.data["points"][0]["group"] in ("Drink", "Food", "Merch")

    # 2. Heatmap: dataset-wide correlation (0 columns) AND 2-col crosstab
    corr_hm = build_chart_payload(
        df,
        kind="heatmap",
        columns=[],
        column_types={"revenue": "numeric", "ad_spend": "numeric"},
        options=ChartOptions(),
    )
    assert corr_hm.type == "heatmap"
    assert corr_hm.data["mode"] == "correlation"
    assert len(corr_hm.data["cells"]) == 4

    ct_hm = build_chart_payload(
        df,
        kind="auto",
        columns=["category", "sub_category"],
        column_types={"category": "categorical", "sub_category": "categorical"},
        options=ChartOptions(),
    )
    assert ct_hm.type == "heatmap"
    assert ct_hm.data["mode"] == "crosstab"

    # 3. Treemap: 2-level hierarchy weighted by revenue
    treemap = build_chart_payload(
        df,
        kind="treemap",
        columns=["category", "sub_category", "revenue"],
        column_types={
            "category": "categorical",
            "sub_category": "categorical",
            "revenue": "numeric",
        },
        options=ChartOptions(),
    )
    assert treemap.type == "treemap"
    assert treemap.stats["metric"] == "sum"
    assert treemap.stats["leafCount"] >= 3

    # 4. Auto boolean -> donut
    donut = build_chart_payload(
        df,
        kind="auto",
        columns=["is_member"],
        column_types={"is_member": "boolean"},
        options=ChartOptions(),
    )
    assert donut.type == "donut"
    assert len(donut.data["slices"]) == 2

    # 5. Auto ordinal (likert) -> likert diverging stacked
    likert = build_chart_payload(
        df,
        kind="auto",
        columns=["satisfaction"],
        column_types={"satisfaction": "ordinal"},
        column_sub_types={"satisfaction": "likert"},
        options=ChartOptions(),
    )
    assert likert.type == "likert"
    assert likert.data["neutralIndex"] == 2
    assert likert.data["items"][0]["netAgreement"] > 0

    # 6. QQ-Plot normal quantiles
    qq = build_chart_payload(
        df,
        kind="qqplot",
        columns=["revenue"],
        column_types={"revenue": "numeric"},
        options=ChartOptions(),
    )
    assert qq.type == "qqplot"
    assert len(qq.data["points"]) == 8
    assert qq.data["line"]["slope"] > 0

    # 7. Missing Matrix
    mm = build_chart_payload(
        df,
        kind="missing_matrix",
        columns=[],
        column_types={},
        options=ChartOptions(),
    )
    assert mm.type == "missing_matrix"
    assert mm.stats["rowsWithAnyMissing"] == 1
    assert len(mm.data["grid"]) == 8

    # 8. Regression checks: reversed column order for Treemap/Donut + constant QQPlot + weighted Bar
    rev_tree = build_chart_payload(
        df,
        kind="treemap",
        columns=["revenue", "category"],
        column_types={"revenue": "numeric", "category": "categorical"},
        options=ChartOptions(),
    )
    assert rev_tree.stats["metric"] == "sum"
    assert rev_tree.stats["totalValue"] == 1960.0

    rev_donut = build_chart_payload(
        df,
        kind="donut",
        columns=["revenue", "category"],
        column_types={"revenue": "numeric", "category": "categorical"},
        options=ChartOptions(),
    )
    assert rev_donut.stats["metric"] == "sum"
    assert rev_donut.stats["unique"] == 3

    weighted_bar = build_chart_payload(
        df,
        kind="bar",
        columns=["category", "revenue"],
        column_types={"category": "categorical", "revenue": "numeric"},
        options=ChartOptions(),
    )
    assert weighted_bar.data["items"][0]["label"] == "Food"
    assert weighted_bar.data["items"][0]["count"] == 750.0

    const_df = pl.DataFrame({"c": [5.0, 5.0, 5.0, 5.0]})
    qq_const = build_chart_payload(
        const_df,
        kind="qqplot",
        columns=["c"],
        column_types={"c": "numeric"},
        options=ChartOptions(),
    )
    assert qq_const.stats["std"] == 0.0
    assert qq_const.data["line"]["slope"] == 0.0


async def test_visual_board_single_pass_and_endpoint(tmp_path: Path) -> None:
    df = pl.DataFrame(
        {
            "order_id": ["O1", "O2", "O3", "O4", "O5", "O6"],
            "order_time": [
                "2026-06-01 09:00:00",
                "2026-06-02 10:00:00",
                "2026-06-03 11:00:00",
                "2026-06-04 12:00:00",
                "2026-06-05 13:00:00",
                "2026-06-06 14:00:00",
            ],
            "category": ["Drink", "Drink", "Food", "Food", "Merch", "Drink"],
            "sub_category": ["Coffee", "Tea", "Bread", "Cake", "Cup", "Coffee"],
            "revenue_vnd": [100.0, 150.0, 200.0, 250.0, 300.0, 350.0],
            "ad_spend": [10.0, 15.0, 20.0, 25.0, 30.0, 35.0],
            "is_vip": [True, False, True, True, False, True],
            "rating": [5, 4, 3, 5, 2, 4],
            "all_null": [None, None, None, None, None, None],
        }
    )

    board = build_visual_board(
        df,
        column_types={
            "order_id": "id",
            "order_time": "datetime",
            "category": "categorical",
            "sub_category": "categorical",
            "revenue_vnd": "numeric",
            "ad_spend": "numeric",
            "is_vip": "boolean",
            "rating": "ordinal",
        },
        column_sub_types={"revenue_vnd": "currency", "rating": "likert"},
    )

    assert board["totalCharts"] >= 9
    assert board["datasetCols"] == 9
    chart_types = [it["payload"]["type"] for it in board["items"]]
    sections = {it["section"] for it in board["items"]}
    assert sections == {"overview", "relationships", "distributions"}
    for expected in ("missing_matrix", "heatmap", "likert", "timeseries", "scatter", "boxplot", "treemap", "histogram", "qqplot", "donut", "bar"):
        assert expected in chart_types

    # Verify ID column is excluded from per-column distribution cards
    dist_cols = [it["columnRef"] for it in board["items"] if it["section"] == "distributions"]
    assert "order_id" not in dist_cols
    assert "all_null" not in dist_cols

    # Verify HTTP /internal/visual-board endpoint
    local_root = tmp_path / "storage"
    parquet_rel = "workspaces/ws_vb/parquet/ds1/v1.parquet"
    parquet_abs = local_root / parquet_rel
    parquet_abs.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_abs)

    settings = Settings(storage_driver="local", local_storage_dir=str(local_root))
    app = create_app()
    app.state.storage_client = ObjectStorageClient(settings)

    payload = {
        "workspace_id": "ws_vb",
        "parquet_path": parquet_rel,
        "column_types": {"order_id": "id", "revenue_vnd": "numeric", "ad_spend": "numeric"},
    }
    raw = json.dumps(payload).encode("utf-8")
    secret = get_settings().internal_service_secret.get_secret_value()
    ts, sig = sign_internal_request(secret, "POST", "/internal/visual-board", raw)
    headers = {
        "Content-Type": "application/json",
        HEADER_TIMESTAMP: ts,
        HEADER_SIGNATURE: sig,
        HEADER_WORKSPACE_ID: "ws_vb",
    }

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/internal/visual-board", content=raw, headers=headers)

    assert resp.status_code == 200
    body = resp.json()
    assert body["totalCharts"] >= 7
