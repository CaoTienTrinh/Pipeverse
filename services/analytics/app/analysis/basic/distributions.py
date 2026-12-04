from __future__ import annotations

import math

_EPS = 1e-14
_FPMIN = 1e-300
_MAX_ITER = 250


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for incomplete beta function via modified Lentz's method."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d

    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c

        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break

    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b) accurate to ~1e-14."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if a <= 0.0 or b <= 0.0:
        raise ValueError("betainc parameters a and b must be positive")

    ln_beta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) - ln_beta)

    if x < (a + 1.0) / (a + b + 2.0):
        return max(0.0, min(1.0, front * _betacf(a, b, x) / a))
    return max(0.0, min(1.0, 1.0 - front * _betacf(b, a, 1.0 - x) / b))


def _gammainc_series_p(a: float, x: float) -> float:
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gammainc_cf_q(a: float, x: float) -> float:
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b if abs(b) >= _FPMIN else 1.0 / _FPMIN
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammainc_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma Q(a, x) = 1 - P(a, x)."""
    if x <= 0.0:
        return 1.0
    if a <= 0.0:
        raise ValueError("Parameter a must be positive")
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gammainc_series_p(a, x)))
    return max(0.0, min(1.0, _gammainc_cf_q(a, x)))


def normal_two_tailed_p(z: float) -> float:
    """Two-tailed p-value for standard normal Z statistic."""
    if not math.isfinite(z):
        return 0.0
    return max(0.0, min(1.0, math.erfc(abs(z) / math.sqrt(2.0))))


def student_t_two_tailed_p(t_stat: float, df: float) -> float:
    """Exact two-tailed p-value for Student's t distribution."""
    if df <= 0.0:
        return 1.0
    if not math.isfinite(t_stat):
        return 0.0
    if t_stat == 0.0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return max(0.0, min(1.0, betainc(0.5 * df, 0.5, x)))


def student_t_critical_95(df: float) -> float:
    """Approximate two-tailed 95% critical value t_{0.025, df} (Cornish-Fisher expansion)."""
    if df <= 1:
        return 12.7062
    if df == 2:
        return 4.3027
    z = 1.959963984540054
    g1 = (z**3 + z) / 4.0
    g2 = (5 * z**5 + 16 * z**3 + 3 * z) / 96.0
    g3 = (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / 384.0
    return z + g1 / df + g2 / (df**2) + g3 / (df**3)


def f_survival_p(f_stat: float, df1: float, df2: float) -> float:
    """Upper-tail p-value P(F >= f_stat) for Snedecor's F(df1, df2)."""
    if f_stat <= 0.0 or df1 <= 0.0 or df2 <= 0.0:
        return 1.0
    if not math.isfinite(f_stat):
        return 0.0
    x = df2 / (df2 + df1 * f_stat)
    return max(0.0, min(1.0, betainc(0.5 * df2, 0.5 * df1, x)))


def chi2_survival_p(chi2_stat: float, df: float) -> float:
    """Upper-tail p-value P(Chi2 >= chi2_stat) with df degrees of freedom."""
    if chi2_stat <= 0.0 or df <= 0.0:
        return 1.0
    if not math.isfinite(chi2_stat):
        return 0.0
    return gammainc_q(0.5 * df, 0.5 * chi2_stat)


def jarque_bera_test(n: int, skew: float, excess_kurtosis: float) -> tuple[float, float]:
    """Jarque-Bera test statistic and p-value (df=2) for normality."""
    if n < 8 or not (math.isfinite(skew) and math.isfinite(excess_kurtosis)):
        return 0.0, 1.0
    jb = (n / 6.0) * (skew * skew + 0.25 * (excess_kurtosis * excess_kurtosis))
    return jb, chi2_survival_p(jb, 2.0)


def benjamini_hochberg_fdr(p_values: list[float]) -> list[float]:
    """Adjust p-values using Benjamini-Hochberg False Discovery Rate control."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda item: item[1])
    q_values = [1.0] * m
    prev_q = 1.0
    for rank_rev in range(m - 1, -1, -1):
        orig_idx, p_val = indexed[rank_rev]
        rank = rank_rev + 1
        raw_q = (p_val * m) / rank
        prev_q = min(prev_q, raw_q, 1.0)
        q_values[orig_idx] = max(0.0, prev_q)
    return q_values
