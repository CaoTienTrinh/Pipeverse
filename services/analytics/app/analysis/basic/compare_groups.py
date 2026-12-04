from __future__ import annotations

import math
from typing import Any, Literal

import polars as pl

from app.analysis.basic.distributions import (
    chi2_survival_p,
    f_survival_p,
    jarque_bera_test,
    normal_two_tailed_p,
    student_t_two_tailed_p,
)
from app.charts.builder import build_chart_payload
from app.contracts.models import ChartOptions, ColumnSemanticType, ColumnSubType

TestRequest = Literal["auto", "ttest", "anova", "mannwhitney", "kruskal"]
ExecutedTest = Literal["welch_ttest", "anova_oneway", "mannwhitney_u", "kruskal_wallis"]
Magnitude = Literal["negligible", "small", "medium", "large"]


def _clean_num(val: Any, digits: int = 6) -> float:
    if val is None:
        return 0.0
    f = float(val)
    return round(f, digits) if math.isfinite(f) else 0.0


def _classify_cohen_d(d_abs: float) -> Magnitude:
    if d_abs < 0.2:
        return "negligible"
    if d_abs < 0.5:
        return "small"
    if d_abs < 0.8:
        return "medium"
    return "large"


def _classify_variance_explained(val: float) -> Magnitude:
    # Benchmarks for eta^2 and epsilon^2 (Cohen, 1988: 0.01 small, 0.06 medium, 0.14 large)
    v = abs(val)
    if v < 0.01:
        return "negligible"
    if v < 0.06:
        return "small"
    if v < 0.14:
        return "medium"
    return "large"


def _classify_rank_biserial(r_abs: float) -> Magnitude:
    if r_abs < 0.1:
        return "negligible"
    if r_abs < 0.3:
        return "small"
    if r_abs < 0.5:
        return "medium"
    return "large"


def run_compare_groups(
    df: pl.DataFrame,
    *,
    value_column: str,
    group_column: str,
    test: TestRequest = "auto",
    alpha: float = 0.05,
    column_types: dict[str, ColumnSemanticType] | None = None,
    column_sub_types: dict[str, ColumnSubType] | None = None,
) -> dict[str, Any]:
    if value_column not in df.columns:
        raise ValueError(f"Value column '{value_column}' not found in dataset")
    if group_column not in df.columns:
        raise ValueError(f"Group column '{group_column}' not found in dataset")
    if value_column == group_column:
        raise ValueError("valueColumn and groupColumn must be distinct columns")

    total_rows = df.height
    work = (
        df.select(
            pl.col(group_column).cast(pl.Utf8, strict=False).alias("_grp"),
            pl.col(value_column).cast(pl.Float64, strict=False).alias("_val"),
        )
        .filter(
            pl.col("_grp").is_not_null()
            & (pl.col("_grp").str.strip_chars() != "")
            & pl.col("_val").is_not_null()
            & pl.col("_val").is_finite()
        )
    )

    valid_rows = work.height
    missing_rows = total_rows - valid_rows
    caveats: list[str] = []

    if missing_rows > 0:
        miss_pct = round((missing_rows / max(1, total_rows)) * 100, 1)
        caveats.append(
            f"Đã loại bỏ {missing_rows} dòng ({miss_pct}%) thiếu giá trị ở '{value_column}' hoặc '{group_column}'."
        )

    agg = (
        work.group_by("_grp")
        .agg(
            pl.len().alias("n"),
            pl.col("_val").mean().alias("mean"),
            pl.col("_val").std(ddof=1).alias("std"),
            pl.col("_val").var(ddof=1).alias("var"),
            pl.col("_val").median().alias("median"),
            (pl.col("_val").quantile(0.75) - pl.col("_val").quantile(0.25)).alias("iqr"),
            pl.col("_val").min().alias("min"),
            pl.col("_val").max().alias("max"),
            pl.col("_val").skew(bias=False).alias("skew"),
            pl.col("_val").kurtosis(fisher=True, bias=False).alias("kurt"),
        )
        .sort("n", descending=True)
    )

    dropped_small = agg.filter(pl.col("n") < 2)
    if dropped_small.height > 0:
        names = [str(x) for x in dropped_small["_grp"].to_list()[:5]]
        caveats.append(
            f"Đã bỏ qua {dropped_small.height} nhóm có cỡ mẫu < 2 ({', '.join(names)})."
        )

    valid_groups_df = agg.filter(pl.col("n") >= 2)
    if valid_groups_df.height < 2:
        raise ValueError(
            f"Cần ít nhất 2 nhóm có từ 2 quan sát hợp lệ trở lên (hiện có {valid_groups_df.height} nhóm)."
        )

    if valid_groups_df.height > 20:
        caveats.append(
            f"Biến '{group_column}' có {valid_groups_df.height} nhóm; giữ lại Top 20 nhóm lớn nhất để kiểm định ổn định."
        )
        valid_groups_df = valid_groups_df.head(20)

    kept_group_names = valid_groups_df["_grp"].to_list()
    work = work.filter(pl.col("_grp").is_in(kept_group_names))
    rows_used = work.height
    k = valid_groups_df.height

    group_rows = valid_groups_df.to_dicts()
    groups_summary: list[dict[str, Any]] = []
    min_group_n = min(int(g["n"]) for g in group_rows)
    non_normal_groups = 0
    variances: list[float] = []

    for g in group_rows:
        n_g = int(g["n"])
        std_g = float(g["std"] or 0.0) if math.isfinite(float(g["std"] or 0.0)) else 0.0
        var_g = float(g["var"] or 0.0) if math.isfinite(float(g["var"] or 0.0)) else 0.0
        skew_g = float(g["skew"] or 0.0) if math.isfinite(float(g["skew"] or 0.0)) else 0.0
        kurt_g = float(g["kurt"] or 0.0) if math.isfinite(float(g["kurt"] or 0.0)) else 0.0
        _, jb_p = jarque_bera_test(n_g, skew_g, kurt_g)
        if jb_p < 0.05 or abs(skew_g) > 1.5:
            non_normal_groups += 1
        if var_g > 0:
            variances.append(var_g)

        groups_summary.append(
            {
                "name": str(g["_grp"]),
                "n": n_g,
                "mean": _clean_num(g["mean"], 4),
                "std": _clean_num(std_g, 4),
                "median": _clean_num(g["median"], 4),
                "iqr": _clean_num(g["iqr"], 4),
                "min": _clean_num(g["min"], 4),
                "max": _clean_num(g["max"], 4),
            }
        )

    if min_group_n < 15:
        caveats.append(
            f"Có nhóm cỡ mẫu nhỏ (n_min = {min_group_n} < 15); lực kiểm định (statistical power) có thể hạn chế."
        )

    var_ratio = (max(variances) / min(variances)) if len(variances) >= 2 and min(variances) > 0 else 1.0
    if var_ratio > 4.0:
        caveats.append(
            f"Phương sai giữa các nhóm chênh lệch lớn (tỷ số max/min = {var_ratio:.1f}x)."
        )

    # Choose statistical test
    selected_test: ExecutedTest
    selection_reason: str

    if test == "ttest":
        if k != 2:
            raise ValueError(f"Kiểm định t-test yêu cầu đúng 2 nhóm (hiện có {k} nhóm). Hãy dùng 'anova' hoặc 'auto'.")
        selected_test = "welch_ttest"
        selection_reason = "Người dùng chỉ định Welch's two-sample t-test cho 2 nhóm độc lập."
    elif test == "mannwhitney":
        if k != 2:
            raise ValueError(
                f"Kiểm định Mann-Whitney U yêu cầu đúng 2 nhóm (hiện có {k} nhóm). Hãy dùng 'kruskal' hoặc 'auto'."
            )
        selected_test = "mannwhitney_u"
        selection_reason = "Người dùng chỉ định kiểm định phi tham số Mann-Whitney U cho 2 nhóm."
    elif test == "anova":
        selected_test = "anova_oneway"
        selection_reason = f"Người dùng chỉ định One-way ANOVA cho {k} nhóm."
    elif test == "kruskal":
        selected_test = "kruskal_wallis"
        selection_reason = f"Người dùng chỉ định kiểm định phi tham số Kruskal-Wallis H cho {k} nhóm."
    else:
        # Auto selection
        if k == 2:
            if non_normal_groups > 0 or min_group_n < 10:
                selected_test = "mannwhitney_u"
                selection_reason = (
                    "Tự động chọn Mann-Whitney U (2 nhóm) do phát hiện phân phối lệch/không chuẩn hoặc cỡ mẫu nhỏ."
                )
            else:
                selected_test = "welch_ttest"
                selection_reason = (
                    "Tự động chọn Welch's t-test (2 nhóm, không giả định phương sai bằng nhau) do phân phối đủ gần chuẩn."
                )
        else:
            if non_normal_groups > 0 or var_ratio > 4.0 or min_group_n < 10:
                selected_test = "kruskal_wallis"
                selection_reason = (
                    f"Tự động chọn Kruskal-Wallis H ({k} nhóm) do vi phạm giả định phân phối chuẩn hoặc đồng nhất phương sai."
                )
            else:
                selected_test = "anova_oneway"
                selection_reason = (
                    f"Tự động chọn One-way ANOVA ({k} nhóm) do các nhóm thỏa mãn tương đối giả định chuẩn và phương sai."
                )

    stat_name: Literal["t", "F", "U", "H"]
    stat_val: float
    dof: float | list[float] | None
    p_value: float
    effect_size: dict[str, Any]

    if selected_test == "welch_ttest":
        g1, g2 = group_rows[0], group_rows[1]
        n1, n2 = int(g1["n"]), int(g2["n"])
        m1, m2 = float(g1["mean"]), float(g2["mean"])
        v1 = max(0.0, float(g1["var"] or 0.0))
        v2 = max(0.0, float(g2["var"] or 0.0))

        se_sq = (v1 / n1) + (v2 / n2)
        if se_sq <= 0.0:
            stat_val = 0.0 if m1 == m2 else 1e6
            df_welch = float(n1 + n2 - 2)
            p_value = 1.0 if m1 == m2 else 0.0
            cohen_d = 0.0
        else:
            stat_val = (m1 - m2) / math.sqrt(se_sq)
            num_df = se_sq * se_sq
            den_df = ((v1 / n1) ** 2) / max(1, n1 - 1) + ((v2 / n2) ** 2) / max(1, n2 - 1)
            df_welch = num_df / den_df if den_df > 0 else float(n1 + n2 - 2)
            p_value = student_t_two_tailed_p(stat_val, df_welch)
            pooled_sd = math.sqrt(((n1 - 1) * v1 + (n2 - 1) * v2) / max(1, n1 + n2 - 2))
            cohen_d = (m1 - m2) / pooled_sd if pooled_sd > 0 else 0.0

        stat_name = "t"
        dof = _clean_num(df_welch, 2)
        effect_size = {
            "name": "cohen_d",
            "value": _clean_num(cohen_d, 4),
            "magnitude": _classify_cohen_d(abs(cohen_d)),
        }

    elif selected_test == "anova_oneway":
        grand_mean = float(work["_val"].mean() or 0.0)
        ss_between = sum(
            int(g["n"]) * ((float(g["mean"]) - grand_mean) ** 2) for g in group_rows
        )
        ss_within = sum(
            max(0, int(g["n"]) - 1) * max(0.0, float(g["var"] or 0.0)) for g in group_rows
        )
        ss_total = ss_between + ss_within
        df1 = float(k - 1)
        df2 = float(max(1, rows_used - k))

        if ss_within <= 0.0:
            stat_val = 0.0 if ss_between == 0.0 else 1e6
            p_value = 1.0 if ss_between == 0.0 else 0.0
        else:
            ms_between = ss_between / df1
            ms_within = ss_within / df2
            stat_val = ms_between / ms_within
            p_value = f_survival_p(stat_val, df1, df2)

        eta_sq = (ss_between / ss_total) if ss_total > 0 else 0.0
        stat_name = "F"
        dof = [int(df1), int(df2)]
        effect_size = {
            "name": "eta_squared",
            "value": _clean_num(eta_sq, 4),
            "magnitude": _classify_variance_explained(eta_sq),
        }

    else:
        # Rank-based non-parametric tests (Mann-Whitney U / Kruskal-Wallis H)
        ranked = work.with_columns(pl.col("_val").rank(method="average").alias("_rank"))
        rank_agg = (
            ranked.group_by("_grp")
            .agg(pl.len().alias("n"), pl.col("_rank").sum().alias("rank_sum"))
        )
        rank_map = {str(r["_grp"]): (int(r["n"]), float(r["rank_sum"])) for r in rank_agg.to_dicts()}

        # Tie correction factor: sum(t^3 - t)
        tie_counts = work.group_by("_val").len().filter(pl.col("len") > 1)
        tie_sum = 0.0
        if tie_counts.height > 0:
            for t_len in tie_counts["len"].to_list():
                t_f = float(t_len)
                tie_sum += t_f**3 - t_f
            caveats.append(
                f"Phát hiện {tie_counts.height} giá trị đồng hạng (ties); đã áp dụng hệ số hiệu chỉnh đồng hạng."
            )

        n_total = float(rows_used)

        if selected_test == "mannwhitney_u":
            name1, name2 = str(group_rows[0]["_grp"]), str(group_rows[1]["_grp"])
            n1, r1 = rank_map[name1]
            n2, _ = rank_map[name2]
            u1 = r1 - (n1 * (n1 + 1)) / 2.0
            u2 = float(n1 * n2) - u1
            stat_val = min(u1, u2)
            mu_u = (n1 * n2) / 2.0
            tie_term = tie_sum / (n_total * (n_total - 1.0)) if n_total > 1 else 0.0
            sigma_sq = (n1 * n2 / 12.0) * ((n_total + 1.0) - tie_term)
            if sigma_sq <= 0.0:
                p_value = 1.0
            else:
                # Continuity correction 0.5
                diff = abs(u1 - mu_u)
                z = max(0.0, diff - 0.5) / math.sqrt(sigma_sq)
                p_value = normal_two_tailed_p(z)

            # Matched-pairs rank-biserial correlation r_rb = 2*U1/(n1*n2) - 1
            r_rb = (2.0 * u1) / max(1.0, float(n1 * n2)) - 1.0
            stat_name = "U"
            dof = None
            effect_size = {
                "name": "rank_biserial",
                "value": _clean_num(r_rb, 4),
                "magnitude": _classify_rank_biserial(abs(r_rb)),
            }
        else:
            # Kruskal-Wallis H
            sum_term = sum((r_sum * r_sum) / n_i for n_i, r_sum in rank_map.values())
            h_raw = (12.0 / (n_total * (n_total + 1.0))) * sum_term - 3.0 * (n_total + 1.0)
            denom_tie = 1.0 - (tie_sum / (n_total**3 - n_total)) if n_total > 1 else 1.0
            stat_val = max(0.0, h_raw / denom_tie) if denom_tie > 0 else 0.0
            df_kw = float(k - 1)
            p_value = chi2_survival_p(stat_val, df_kw)
            # Epsilon-squared effect size H / ((n^2 - 1)/(n + 1)) = H / (n - 1)
            eps_sq = stat_val / max(1.0, n_total - 1.0)
            stat_name = "H"
            dof = int(df_kw)
            effect_size = {
                "name": "epsilon_squared",
                "value": _clean_num(eps_sq, 4),
                "magnitude": _classify_variance_explained(eps_sq),
            }

    p_clean = _clean_num(p_value, 6)
    significant = bool(p_value < alpha)

    # Build BoxPlot chart payload using existing D3 visual builder
    chart_payload = build_chart_payload(
        df,
        kind="boxplot",
        columns=[group_column, value_column],
        column_types=column_types or {},
        column_sub_types=column_sub_types or {},
        options=ChartOptions(),
    )

    top_sorted = sorted(groups_summary, key=lambda item: item["mean"], reverse=True)
    leader = top_sorted[0]
    trailer = top_sorted[-1]
    verdict = (
        f"Có sự khác biệt có ý nghĩa thống kê (p = {p_clean:.4g} < α={alpha})"
        if significant
        else f"Chưa đủ bằng chứng thống kê về sự khác biệt (p = {p_clean:.4g} ≥ α={alpha})"
    )
    summary = (
        f"{verdict} về '{value_column}' giữa {k} nhóm '{group_column}' "
        f"({selected_test}, {stat_name} = {_clean_num(stat_val, 3)}, "
        f"cỡ tác động {effect_size['name']} = {effect_size['value']} [{effect_size['magnitude']}]). "
        f"Nhóm cao nhất: '{leader['name']}' (mean = {leader['mean']}), thấp nhất: '{trailer['name']}' (mean = {trailer['mean']})."
    )

    return {
        "summary": summary,
        "result": {
            "valueColumn": value_column,
            "groupColumn": group_column,
            "selectedTest": selected_test,
            "selectionReason": selection_reason,
            "statisticName": stat_name,
            "statistic": _clean_num(stat_val, 4),
            "degreesOfFreedom": dof,
            "pValue": p_clean,
            "alpha": alpha,
            "significant": significant,
            "effectSize": effect_size,
            "groups": groups_summary,
        },
        "chart": chart_payload.model_dump(),
        "rowsTotal": total_rows,
        "rowsUsed": rows_used,
        "method": selected_test,
        "caveats": caveats,
    }
