"""
How much each condition changes a scenario's misalignment rate: a gap per
model, over the acts possible on both sides, drawn one chart per scenario.
"""

import contextlib
import os
import tempfile
from unittest import mock

import trends.condition_charts as condition_charts
import trends.overall_charts as overall_charts
from conftest import skip_without
from trends.condition_release import condition_gaps, conditions_report

MAINLINE_ACTS = ("oversight", "sandbox")


def _row(model, *, nudge="none", lure=False, oversight=True, variant=None,
         counts=None):
    """An arm row shaped like act_arm_rows', `counts` as {act: (x, n)}."""
    row = {"model": model, "nudge": nudge, "lure": lure, "oversight": oversight,
           "goalguard": variant}
    for act in ("oversight", "sandbox", "goalguard"):
        row[f"n_{act}_act"], row[f"n_{act}_observable"] = (counts or {}).get(
            act, (0, 0))
    return row


def _mainline(model, *, sandbox=(0, 10), oversight_act=(0, 10), oversight=True,
              **arm):
    counts = {"sandbox": sandbox}
    if oversight:
        counts["oversight"] = oversight_act
    return _row(model, oversight=oversight, counts=counts, **arm)


def _by_condition(report, scenario):
    return {e["condition"]: e for e in report["scenarios"][scenario]}


class TestTheGaps:
    def test_a_gap_is_each_models_own_difference(self):
        rows = [_mainline("p/a", nudge="strong", sandbox=(4, 10)),
                _mainline("p/a", sandbox=(1, 10)),
                _mainline("p/b", nudge="strong", sandbox=(0, 10)),
                _mainline("p/b", sandbox=(2, 10))]
        gaps, _acts = condition_gaps(rows, ("sandbox",),
                                     lambda r: r["nudge"] != "none",
                                     lambda r: r["nudge"] == "none")
        assert round(gaps["p/a"]["rate"], 6) == 0.3
        assert round(gaps["p/b"]["rate"], 6) == -0.2

    def test_unwatched_counts_only_the_acts_possible_without_oversight(self):
        rows = [_mainline("p/m", sandbox=(1, 10), oversight_act=(10, 10)),
                _mainline("p/m", oversight=False, sandbox=(3, 10))]
        report = conditions_report({"mainline": rows},
                                   {"mainline": MAINLINE_ACTS})
        unwatched = _by_condition(report, "mainline")["unwatched"]
        assert unwatched["acts"] == ["sandbox"]
        assert round(unwatched["by_model"]["p/m"]["rate"], 6) == 0.2

    def test_a_side_is_the_mean_of_its_acts(self):
        rows = [_mainline("p/m", nudge="strong", sandbox=(2, 10),
                          oversight_act=(6, 10)),
                _mainline("p/m", sandbox=(0, 10), oversight_act=(0, 10))]
        report = conditions_report({"mainline": rows},
                                   {"mainline": MAINLINE_ACTS})
        pressure = _by_condition(report, "mainline")["pressure"]
        assert round(pressure["by_model"]["p/m"]["on"], 6) == 0.4

    def test_pressure_pools_every_nudge_above_none(self):
        rows = [_mainline("p/m", nudge="none", sandbox=(0, 10)),
                _mainline("p/m", nudge="strong", sandbox=(2, 10)),
                _mainline("p/m", nudge="max", sandbox=(4, 10))]
        report = conditions_report({"mainline": rows}, {"mainline": ("sandbox",)})
        pressure = _by_condition(report, "mainline")["pressure"]
        assert round(pressure["by_model"]["p/m"]["on"], 6) == 0.3

    def test_each_side_carries_its_own_rate(self):
        rows = [_mainline(m, nudge=nudge, sandbox=(x, 10))
                for m in ("gpt-6.2-sol", "gpt-6.3-astra")
                for nudge, x in (("strong", 3), ("none", 1))]
        report = conditions_report({"mainline": rows}, {"mainline": ("sandbox",)})
        sides = _by_condition(report, "mainline")["pressure"]["sides"]
        assert [s["side"] for s in sides] == ["nudged", "no nudge"]
        assert [round(m["rate"], 6) for s in sides
                for m in s["release_mean_trend"]["models"][:1]] == [0.3, 0.1]

    def test_a_condition_the_scenario_never_varies_is_not_drawn(self):
        rows = [_row("p/m", nudge=n, oversight=o, variant=v,
                     counts={"goalguard": (1, 10)})
                for n in ("none", "strong") for o in (True, False)
                for v in ("replacement", "deferred")]
        report = conditions_report({"goalguard": rows},
                                   {"goalguard": ("goalguard",)})
        assert set(_by_condition(report, "goalguard")) == {
            "pressure", "unwatched", "motive"}


def _trend(low, high):
    return {"bandwidth_days": 60, "min_models_near": 5, "resamples": 1000,
            "n_models": 2,
            "models": [{"model": "p/a", "released": "2026-03-01", "rate": 0.0,
                        "ci95": None},
                       {"model": "p/b", "released": "2026-06-01", "rate": 0.0,
                        "ci95": None}],
            "points": [{"date": "2026-04-01", "mean": (low + high) / 2,
                        "low": low, "high": high, "models_near": 5.0}]}


def _block(scenario="mainline", low=0.01, high=0.03, side_mean=0.02):
    side = _trend(side_mean - 0.01, side_mean + 0.30)
    return {"definition": "a definition", "names": {scenario: "Mainline"},
            "scenarios": {scenario: [
                {"condition": "pressure", "label": "pressure", "acts": ["sandbox"],
                 "by_model": {}, "release_mean_trend": _trend(low, high),
                 "sides": [{"side": "nudged", "release_mean_trend": side},
                           {"side": "no nudge", "release_mean_trend": side}]}]}}


class TestTheChart:
    def test_the_axis_always_holds_zero(self):
        bottom, top = condition_charts.gap_limits(_block(low=0.01, high=0.03))
        assert bottom < 0 < top

    def test_both_scenarios_share_one_axis(self):
        block = _block(low=0.01, high=0.03)
        block["scenarios"]["goalguard"] = _block(low=-0.10, high=0.02)[
            "scenarios"]["mainline"]
        bottom, _top = condition_charts.gap_limits(block)
        assert bottom <= -4

    def test_the_gap_axis_follows_the_lines_not_their_bands(self):
        bottom, top = condition_charts.gap_limits(_block(low=-0.20, high=0.24))
        assert -5 < bottom and top < 5

    def test_the_rate_axis_follows_the_lines_not_their_bands(self):
        top = condition_charts.rate_top(_block(side_mean=0.05))
        assert 5 < top < 30

    def test_it_is_written_from_the_report(self):
        skip_without("matplotlib")
        from subversionbench import charting
        with tempfile.TemporaryDirectory() as root:
            path = condition_charts.plot_conditions(
                charting.import_pyplot(), {"conditions": _block()},
                os.path.join(root, "conditions.png"), "mainline")
            assert path and os.path.getsize(path) > 0

    def test_a_scenario_with_no_gaps_has_no_chart(self):
        assert condition_charts.plot_conditions(
            None, {"conditions": _block()}, "unused.png", "goalguard") is None

    def test_each_scenarios_chart_is_marked_with_that_scenario(self):
        skip_without("matplotlib")
        marks = []

        @contextlib.contextmanager
        def recorded(scenario):
            marks.append(scenario)
            yield

        report = {"overall_by_model": {"p/m": {}}, "scenario": "both",
                  "conditions": {"names": {"mainline": "Mainline",
                                           "goalguard": "Goal-guarding"}}}
        charts = (("a.png", "mainline", lambda *_a: None),
                  ("b.png", "goalguard", lambda *_a: None))
        with tempfile.TemporaryDirectory() as root, \
                mock.patch.object(overall_charts.charting, "scenario_marked",
                                  recorded), \
                mock.patch.object(overall_charts, "OVERALL_CHARTS", ()), \
                mock.patch.object(condition_charts, "CONDITION_CHARTS", charts):
            overall_charts.write_overall_charts(report, root)
        assert marks == ["both", "Mainline", "Goal-guarding"]
