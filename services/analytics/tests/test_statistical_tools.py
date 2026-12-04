from __future__ import annotations

import math

import polars as pl

from app.analysis.basic.anomaly import run_detect_anomaly
from app.analysis.basic.compare_groups import run_compare_groups
from app.analysis.basic.correlate import run_correlate
from app.analysis.basic.describe_stats import run_describe_stats
from app.analysis.basic.distributions import (
    benjamini_hochberg_fdr,
    chi2_survival_p,
    f_survival_p,
    student_t_two_tailed_p,
)
from app.cleaning.advisor import suggest_cleaning_from_profile
from app.collectors.catalog_seeds import (
    generate_catalog_dataframe,
    list_catalog_metadata,
)
from app.profiling.profiler import profile_dataframe


def test_distribution_accuracy() -> None:
    # Critical value t_{0.025, df=10} = 2.22813885 -> two-tailed p = 0.05
    p_t = student_t_two_tailed_p(2.22813885, 10.0)
    assert abs(p_t - 0.05) < 1e-5

    # Critical value F_{0.05}(2, 27) = 3.35413 -> upper-tail p = 0.05
    p_f = f_survival_p(3.3541308, 2.0, 27.0)
    assert abs(p_f - 0.05) < 1e-5

    # Chi-squared critical value df=2, p=0.05 -> 5.9914645
    p_chi2 = chi2_survival_p(5.9914645, 2.0)
    assert abs(p_chi2 - 0.05) < 1e-5

    q_vals = benjamini_hochberg_fdr([0.001, 0.02, 0.04, 0.6])
    assert len(q_vals) == 4
    assert q_vals[0] < q_vals[1] <= q_vals[2] < q_vals[3]


def test_compare_groups_parametric_and_nonparametric() -> None:
    df_two = pl.DataFrame(
        {
            "group": ["A"] * 20 + ["B"] * 20,
            "score": [10.0 + (i % 5) * 0.6 for i in range(20)]
            + [16.5 + (i % 5) * 0.6 for i in range(20)],
        }
    )
    res_t = run_compare_groups(
        df_two, value_column="score", group_column="group", test="ttest"
    )
    assert res_t["result"]["selectedTest"] == "welch_ttest"
    assert res_t["result"]["significant"] is True
    assert res_t["result"]["pValue"] < 0.0001
    assert res_t["result"]["effectSize"]["magnitude"] == "large"
    assert res_t["chart"]["type"] == "boxplot"

    res_mw = run_compare_groups(
        df_two, value_column="score", group_column="group", test="mannwhitney"
    )
    assert res_mw["result"]["selectedTest"] == "mannwhitney_u"
    assert res_mw["result"]["significant"] is True

    df_macro = generate_catalog_dataframe("vn-macro-provincial-stats")
    res_multi = run_compare_groups(
        df_macro,
        value_column="grdp_per_capita_million_vnd",
        group_column="region",
        test="auto",
    )
    assert res_multi["result"]["selectedTest"] in ("anova_oneway", "kruskal_wallis")
    assert len(res_multi["result"]["groups"]) == 6
    assert math.isfinite(res_multi["result"]["pValue"])


def test_correlate_pair_and_matrix() -> None:
    df_macro = generate_catalog_dataframe("vn-macro-provincial-stats")
    pair_out = run_correlate(
        df_macro,
        x_column="urbanization_pct",
        y_column="grdp_per_capita_million_vnd",
        method="pearson",
    )
    assert pair_out["result"]["mode"] == "pair"
    pair = pair_out["result"]["pairs"][0]
    assert pair["pearsonR"] > 0.4
    assert pair["significant"] is True
    assert pair["ci95Low"] is not None and pair["ci95High"] is not None
    assert pair_out["chart"]["type"] == "scatter"

    mat_out = run_correlate(df_macro, method="auto")
    assert mat_out["result"]["mode"] == "matrix"
    assert len(mat_out["result"]["pairs"]) >= 10
    assert mat_out["result"]["pairs"][0]["fdrQValue"] is not None
    assert mat_out["chart"]["type"] == "heatmap"


def test_detect_anomaly_and_catalog_seeds() -> None:
    items = list_catalog_metadata()
    assert len(items) == 5
    slugs = {item["slug"] for item in items}
    assert {
        "fnb-coffee-orders-vn",
        "saas-customer-likert-survey",
        "vn-bluechip-ohlcv-daily",
        "vn-macro-provincial-stats",
        "vn-holidays-weather-fx-2026",
    } == slugs

    df_fnb = generate_catalog_dataframe("fnb-coffee-orders-vn")
    assert df_fnb.height == 620
    anom_fnb = run_detect_anomaly(
        df_fnb,
        value_column="revenue_vnd",
        method="mad_zscore",
    )
    assert anom_fnb["result"]["anomalyCount"] >= 4
    assert anom_fnb["chart"]["type"] == "boxplot"

    df_ohlcv = generate_catalog_dataframe("vn-bluechip-ohlcv-daily").filter(
        pl.col("ticker") == "FPT"
    )
    anom_ts = run_detect_anomaly(
        df_ohlcv,
        value_column="volume",
        time_column="trading_date",
        method="auto",
    )
    assert anom_ts["result"]["selectedMethod"] == "rolling_zscore"
    assert anom_ts["result"]["anomalyCount"] >= 1
    assert anom_ts["chart"]["type"] == "timeseries"

    desc = run_describe_stats(df_fnb, columns=["revenue_vnd", "channel"])
    assert len(desc["result"]["columns"]) == 2

    prof = profile_dataframe(df_fnb)
    cleaning = suggest_cleaning_from_profile(prof)
    assert cleaning["result"]["totalSuggestions"] >= 2
