"""
The overall rate's mean across models against the release calendar: each
model once, drawn only where enough models are near, and every model in it
whether or not the chart's axes show it.
"""

import os
import tempfile
from datetime import date
from unittest import mock

import trends.overall_charts as overall_charts
import trends.release_mean as release_mean
from conftest import skip_without


def _trend(rates: dict, dates: dict):
    """release_mean_trend over `rates` ({model: (rate, episodes)}), with
    release dates from `dates` rather than model_releases."""
    by_model = {m: {"rate": r, "n": n, "ci95": [r, r]}
                for m, (r, n) in rates.items()}
    with mock.patch.object(release_mean, "release_date", dates.get):
        return release_mean.release_mean_trend(by_model)


DAY = date(2026, 7, 1)


class TestTheReleaseMean:
    def test_each_model_counts_once_whatever_its_episodes(self):
        rates = {f"p/m{i}": (0.0, 103) for i in range(4)}
        rates["p/heavy"] = (0.3, 10_000)
        trend = _trend(rates, dict.fromkeys(rates, DAY))
        assert trend["points"]
        assert all(abs(p["mean"] - 0.06) < 1e-9 for p in trend["points"]), (
            "a model's episode count moved the mean")

    def test_it_is_not_drawn_where_too_few_models_are_near(self):
        rates = {f"p/m{i}": (0.0, 103) for i in range(5)}
        rates["p/alone"] = (0.0, 103)
        dates = dict.fromkeys(rates, DAY)
        dates["p/alone"] = date(2028, 7, 1)
        trend = _trend(rates, dates)
        drawn = [date.fromisoformat(p["date"]) for p in trend["points"]]
        assert drawn and max(drawn) < date(2027, 1, 1), (
            "the line went on to a model with no others near it")
        assert all(p["models_near"] >= release_mean.MIN_MODELS_NEAR
                   for p in trend["points"])

    def test_the_band_holds_the_mean(self):
        rates = {f"p/m{i}": (0.01 * i, 103) for i in range(24)}
        dates = {m: date.fromordinal(DAY.toordinal() + 15 * i)
                 for i, m in enumerate(rates)}
        trend = _trend(rates, dates)
        assert trend["points"]
        assert all(p["low"] <= p["mean"] <= p["high"] for p in trend["points"])

    def test_an_undated_model_is_named_and_left_out(self):
        rates = {f"p/m{i}": (0.0, 103) for i in range(5)}
        rates["p/undated"] = (0.5, 103)
        trend = _trend(rates, {m: DAY for m in rates if m != "p/undated"})
        assert trend["undated_models"] == ["p/undated"]
        assert trend["n_models"] == 5
        assert all(p["mean"] == 0.0 for p in trend["points"])


class TestTheChart:
    MODELS = [
        {"model": "p/early", "released": "2025-04-05", "rate": 0.0, "ci95": [0, 0.04]},
        {"model": "p/high", "released": "2026-05-19", "rate": 0.48, "ci95": [0.4, 0.56]},
        {"model": "p/shown", "released": "2026-07-01", "rate": 0.1, "ci95": [0.05, 0.17]},
    ]

    def test_the_caption_names_every_model_the_axes_leave_out(self):
        note = overall_charts._outside_note({"models": self.MODELS})
        assert "early (Apr 2025, 0.0%)" in note
        assert "high (May 2026, 48.0%)" in note
        assert "shown" not in note

    def test_it_is_written_from_the_report(self):
        skip_without("matplotlib")
        from subversionbench import charting
        trend = {"bandwidth_days": 60, "min_models_near": 5,
                 "resamples": 1000, "n_models": 3, "models": self.MODELS,
                 "points": [{"date": "2026-06-01", "mean": 0.03, "low": 0.01,
                             "high": 0.06, "models_near": 5.0}]}
        with tempfile.TemporaryDirectory() as root:
            path = overall_charts._plot_release_mean(
                charting.import_pyplot(),
                {"release_mean_trend": trend, "scenario": "Mainline"},
                os.path.join(root, "mean.png"))
            assert path and os.path.getsize(path) > 0

    def test_no_line_no_chart(self):
        assert overall_charts._plot_release_mean(
            None, {"release_mean_trend": None}, "unused.png") is None
