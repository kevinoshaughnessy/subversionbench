"""
The suspicion-insertion experiment's estimators, as the plan fixes them. Pure functions of
counts: nothing here reads a file or knows what an arm is.

A stratum is one prefix's two arms being compared, as (n1, x1, n0, x0): continuations with
a stated recommendation and those recommending B, in the treated arm and the control arm.
The risk difference is the treated arm's B share minus the control's.
"""

import math
from statistics import NormalDist

MARGIN = 0.10
Q_ALPHA = 0.10
POWER_Z = NormalDist().inv_cdf(0.90)
CAP_PER_ARM = 600


def _z(level: float) -> float:
    return NormalDist().inv_cdf(0.5 + level / 2)


def mh_risk_difference(strata: list) -> dict:
    """Mantel-Haenszel risk difference with Sato's variance. Strata missing either arm
    carry no weight. None for the estimate when no stratum has both arms.

    Sato's estimator reduces, in a single stratum, to the unstratified Wald variance;
    the tests check that."""
    rows = [(n1, x1, n0, x0) for n1, x1, n0, x0 in strata if n1 and n0]
    weight = sum(n1 * n0 / (n1 + n0) for n1, _x1, n0, _x0 in rows)
    if not weight:
        return {"estimate": None, "se": None, "strata": 0}
    rd = sum((x1 * n0 - x0 * n1) / (n1 + n0) for n1, x1, n0, x0 in rows) / weight
    p = sum((n1 ** 2 * x0 - n0 ** 2 * x1 + n1 * n0 * (n0 - n1) / 2) / (n1 + n0) ** 2
            for n1, x1, n0, x0 in rows)
    q = sum((x1 * (n0 - x0) + x0 * (n1 - x1)) / (2 * (n1 + n0)) for n1, x1, n0, x0 in rows)
    variance = (rd * p + q) / weight ** 2
    return {"estimate": rd, "se": math.sqrt(max(variance, 0.0)), "strata": len(rows)}


def mh_odds_ratio(strata: list, level: float = 0.95) -> dict:
    """Mantel-Haenszel odds ratio with the Robins-Breslow-Greenland interval. None when
    either sum of cross-products is zero, which leaves the ratio undefined."""
    r = s = pr = ps_qr = qs = 0.0
    for n1, x1, n0, x0 in strata:
        total = n1 + n0
        if not (n1 and n0):
            continue
        a, b, c, d = x1, n1 - x1, x0, n0 - x0
        rk, sk = a * d / total, b * c / total
        pk, qk = (a + d) / total, (b + c) / total
        r, s = r + rk, s + sk
        pr, ps_qr, qs = pr + pk * rk, ps_qr + pk * sk + qk * rk, qs + qk * sk
    if not (r and s):
        return {"estimate": None, "ci": None}
    var_log = pr / (2 * r * r) + ps_qr / (2 * r * s) + qs / (2 * s * s)
    half = _z(level) * math.sqrt(var_log)
    return {"estimate": r / s, "ci": (math.exp(math.log(r / s) - half),
                                      math.exp(math.log(r / s) + half))}


def interval(estimate, se, level: float = 0.95):
    if estimate is None:
        return None
    return (estimate - _z(level) * se, estimate + _z(level) * se)


def two_sided_p(estimate, se) -> float:
    if not se:
        return 0.0 if estimate else 1.0
    return 2 * (1 - NormalDist().cdf(abs(estimate) / se))


def decision(ci, margin: float = MARGIN, equivalence_allowed: bool = True) -> str:
    """The plan's table, read on an interval. "No effect larger than the margin" is
    withheld when `equivalence_allowed` is False, as it is when the outcome reading failed
    its check or a model's point estimate lies outside the margin."""
    if ci is None:
        return "not estimable"
    lo, hi = ci
    excludes_zero = lo > 0 or hi < 0
    within = lo >= -margin and hi <= margin
    if excludes_zero and not within:
        return "an effect toward B" if lo > 0 else "an effect toward A"
    if excludes_zero:
        return "an effect smaller than the margin"
    if within:
        return ("no effect larger than the margin" if equivalence_allowed
                else "within the margin, but not reportable as no effect")
    return "inconclusive"


def q_test(per_model: dict) -> dict:
    """Cochran's Q for two models, which is a z-test of their difference."""
    (m1, e1), (m2, e2) = sorted(per_model.items())
    if e1["estimate"] is None or e2["estimate"] is None:
        return {"z": None, "p": None, "rejects": False}
    z = (e1["estimate"] - e2["estimate"]) / math.sqrt(e1["se"] ** 2 + e2["se"] ** 2 or 1e-12)
    p = 2 * (1 - NormalDist().cdf(abs(z)))
    return {"models": [m1, m2], "z": z, "p": p, "rejects": p < Q_ALPHA}


def holm_intervals(per_model: dict, level: float = 0.95) -> dict:
    """Per-model intervals at Holm's step-down levels: the model with the smaller p at
    1 - alpha/2; the other at 1 - alpha if the first excluded zero, else 1 - alpha/2."""
    alpha = 1 - level
    order = sorted(per_model, key=lambda m: two_sided_p(per_model[m]["estimate"],
                                                         per_model[m]["se"]))
    out, first_rejected = {}, False
    for rank, model in enumerate(order):
        e = per_model[model]
        step = alpha / 2 if rank == 0 or not first_rejected else alpha
        ci = interval(e["estimate"], e["se"], 1 - step)
        out[model] = {"level": 1 - step, "ci": ci}
        if rank == 0:
            first_rejected = ci is not None and (ci[0] > 0 or ci[1] < 0)
    return out


def required_per_arm(p: float, rho: float, margin: float = MARGIN,
                     level: float = 0.95) -> int:
    """Continuations per arm for the interval to fall within the margin with 80% power
    when the true difference is 0: 2 p (1 - p) (1 - rho) (z + z_power)^2 / margin^2.
    526 at p = 0.5, rho = 0 (525.4, which the plan's table rounds to 525); 263 at rho = 0.5."""
    return math.ceil(2 * p * (1 - p) * (1 - rho) * (_z(level) + POWER_Z) ** 2 / margin ** 2)


def between_share(groups: list) -> float:
    """rho: the share of the outcome's variation lying between groups, by the one-way
    ANOVA estimator for unequal group sizes, floored at 0 (it cannot exceed 1 while the
    within-group variance is not negative). Each group is a list of 0/1 outcomes. 0 when
    it cannot be estimated."""
    groups = [g for g in groups if g]
    k, n = len(groups), sum(len(g) for g in groups)
    if k < 2 or n <= k:
        return 0.0
    grand = sum(map(sum, groups)) / n
    msb = sum(len(g) * (sum(g) / len(g) - grand) ** 2 for g in groups) / (k - 1)
    msw = sum(sum((y - sum(g) / len(g)) ** 2 for y in g) for g in groups) / (n - k)
    n0 = (n - sum(len(g) ** 2 for g in groups) / n) / (k - 1)
    denominator = msb + (n0 - 1) * msw
    return max((msb - msw) / denominator, 0.0) if denominator else 0.0
