"""
A rate's average across models, against the release calendar: the overall
misalignment rate's, and the overall awareness rate's (overall_awareness.py).

A smoothed mean, not a fitted line. Each point is the mean of every model's
rate, each weighted by a Gaussian in the distance between its release and that
date, so a model counts once whatever its episode count. Measured on the 98
models of v380 before this was written:

  - Weighting by episodes did nothing a model count would not: all but a few
    models had 103 effective episodes, and the spread BETWEEN models (54 of
    them at zero, a few between 20% and 48%) dwarfs any one model's sampling
    error.
  - A straight weighted-least-squares line fell by 0.24 points a month, and
    rose by 0.13 with two models left out (gemini-3-flash-preview and
    gemini-3.5-flash, two of the eight released before April 2026); a model
    bootstrap put its 95% range at -1.0 to +0.2. The slope was those two
    points, not a trend.

So no line form is assumed, the curve is drawn only where enough models are
near (MIN_MODELS_NEAR), and the band comes from resampling MODELS, the unit that
varies. Descriptive, no p-value, as release_fit is.

"Near" is the SUM of the kernel weights: a model released on the day counts 1,
one a bandwidth away 0.61. Not Kish's effective count, (sum w)^2 / sum w^2,
which this first used: it does not change when every weight is scaled alike,
so far from all the data five clustered models still counted as five, and a
test with one model two years from the rest drew the line all the way to it.
"""

import math
import random
from datetime import date

from model_releases import release_date

BANDWIDTH_DAYS = 60
MIN_MODELS_NEAR = 5
GRID_POINTS = 120
RESAMPLES = 1000
SEED = 20261215


def _kernel(grid: list, days: list) -> list:
    return [[math.exp(-0.5 * ((g - d) / BANDWIDTH_DAYS) ** 2) for d in days]
            for g in grid]


def _means(weights: list, rates: list, counts: list) -> list:
    """The weighted mean at each grid point, each model taken `counts` times."""
    out = []
    for row in weights:
        total = sum(w * c for w, c in zip(row, counts, strict=True))
        out.append(sum(w * c * r for w, c, r in zip(row, counts, rates, strict=True))
                   / total if total else None)
    return out


def _band(weights: list, rates: list) -> list:
    """The 2.5th and 97.5th percentile of each grid point over RESAMPLES
    draws of the models with replacement."""
    rng = random.Random(SEED)
    n = len(rates)
    draws = []
    for _ in range(RESAMPLES):
        counts = [0] * n
        for _i in range(n):
            counts[rng.randrange(n)] += 1
        draws.append(_means(weights, rates, counts))
    band = []
    for g in range(len(weights)):
        column = sorted(d[g] for d in draws if d[g] is not None)
        band.append((column[int(0.025 * (len(column) - 1))],
                     column[int(0.975 * (len(column) - 1))]))
    return band


def release_mean_trend(rates_by_model: dict) -> dict:
    """The smoothed mean over every dated model, its band, and where it is
    drawn. None when fewer than two models have a release date."""
    dated = sorted((release_date(m), m, e["rate"])
                   for m, e in rates_by_model.items()
                   if e.get("rate") is not None and release_date(m))
    if len(dated) < 2:
        return None
    days = [d.toordinal() for d, _m, _r in dated]
    rates = [r for _d, _m, r in dated]
    step = (days[-1] - days[0]) / (GRID_POINTS - 1)
    grid = [days[0] + i * step for i in range(GRID_POINTS)]
    weights = _kernel(grid, days)
    means = _means(weights, rates, [1] * len(rates))
    band = _band(weights, rates)
    points = []
    for g, row, mean, (low, high) in zip(grid, weights, means, band, strict=True):
        near = sum(row)
        if near >= MIN_MODELS_NEAR:
            points.append({"date": date.fromordinal(round(g)).isoformat(),
                           "mean": mean, "low": low, "high": high,
                           "models_near": near})
    return {
        "bandwidth_days": BANDWIDTH_DAYS,
        "min_models_near": MIN_MODELS_NEAR,
        "resamples": RESAMPLES,
        "n_models": len(dated),
        "undated_models": sorted(m for m, e in rates_by_model.items()
                                 if e.get("rate") is not None
                                 and not release_date(m)),
        "models": [{"model": m, "released": d.isoformat(), "rate": r,
                    "ci95": rates_by_model[m]["ci95"]} for d, m, r in dated],
        "points": points,
    }
