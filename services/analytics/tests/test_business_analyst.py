from __future__ import annotations

import polars as pl

from app.packs.retail.business_analyst import run_business_analysis


def test_business_analyst_kpis_pareto_rhythm_and_rfm() -> None:
    df = pl.DataFrame(
        {
            "order_id": ["O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8"],
            "customer_id": ["C1", "C1", "C2", "C3", "C1", "C2", "C4", "C2"],
            "order_time": [
                "2026-06-01 09:00:00",
                "2026-06-02 09:30:00",
                "2026-06-03 14:00:00",
                "2026-06-04 10:00:00",  # C3 never returns -> At-Risk candidate
                "2026-06-20 09:15:00",
                "2026-06-22 09:45:00",
                "2026-06-25 16:00:00",
                "2026-06-26 09:20:00",
            ],
            "product": [
                "Ca phe sua",
                "Ca phe sua",
                "Tra dao",
                "Matcha",
                "Ca phe sua",
                "Ca phe sua",
                "Bac xiu",
                "Tra dao",
            ],
            "revenue_vnd": [50000, 60000, 45000, 55000, 70000, 80000, 40000, 65000],
        }
    )

    report = run_business_analysis(df)

    assert report["appliedMapping"]["revenueColumn"] == "revenue_vnd"
    assert report["appliedMapping"]["timeColumn"] == "order_time"
    assert report["appliedMapping"]["productColumn"] == "product"
    assert report["appliedMapping"]["customerColumn"] == "customer_id"

    assert report["kpis"]["totalRevenue"] == 465000.0
    assert report["kpis"]["totalOrders"] == 8
    assert report["kpis"]["uniqueCustomers"] == 4
    assert report["kpis"]["periodGrowthPct"] is not None
    assert report["kpis"]["periodGrowthPct"] > 0

    assert report["topProducts"] is not None
    assert report["topProducts"]["items"][0]["name"] == "Ca phe sua"
    assert report["topProducts"]["pareto80Count"] >= 1

    assert report["timeRhythm"] is not None
    assert report["timeRhythm"]["peakHour"] == 9

    assert report["customerRfm"] is not None
    at_risk_ids = {c["customerId"] for c in report["customerRfm"]["atRiskCustomers"]}
    assert "C3" in at_risk_ids
    assert len(report["insights"]) >= 3
