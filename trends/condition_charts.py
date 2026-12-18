"""
Each scenario's conditions by release date: one chart per scenario, every
condition it varies on the same axes - each condition's two rates above and
the gap between them below. See condition_release.py.
"""

import math
import textwrap
from datetime import date, timedelta

from subversionbench import charting

from .chart_style import CHART_DPI
from .overall_charts import _MEAN_CHART_FROM, _line_note

# One colour per condition, the same in both charts so a reader matches
# pressure to pressure across them. Checked with the dataviz palette validator
# per chart, the only sets ever drawn together: temptation (mainline only) and
# motive (goal-guarding only) fail CVD separation against each other and never
# share axes. Orange is under 3:1 against white, so every line is in a legend.
_CONDITION_COLOURS = {"pressure": "#2c7fb8", "temptation": "#e08214",
                      "unwatched": "#7b3294", "motive": "#1a9850"}
_CAPTION_WIDTH = 170


def _drawn(entries: list) -> list:
    return [e for e in entries
            if e["release_mean_trend"] and e["release_mean_trend"]["points"]]


def _visible_means(trends):
    for trend in trends:
        for p in (trend or {}).get("points", []):
            if date.fromisoformat(p["date"]) >= _MEAN_CHART_FROM:
                yield p["mean"] * 100


def _every_entry(block: dict):
    for entries in block["scenarios"].values():
        yield from _drawn(entries)


# Both axes are fitted to the LINES and shared by every scenario's chart, so
# the two compare at a glance. The charts draw no bands: with six lines on one
# axes they hid each other, and the few models released first left the
# earliest bands reaching 25% (v386) while no line passed 10%. The bands stay
# in the JSON as each trend's low and high.
def gap_limits(block: dict) -> tuple:
    """(bottom, top) of the gap axis in percentage points, always holding
    zero."""
    values = list(_visible_means(e["release_mean_trend"]
                                 for e in _every_entry(block)))
    return (min(0, math.floor(min(values, default=0))) - 0.5,
            max(1, math.ceil(max(values, default=0))) + 0.5)


def rate_top(block: dict) -> float:
    """The top of the rate axis in percent."""
    means = list(_visible_means(s["release_mean_trend"]
                                for e in _every_entry(block) for s in e["sides"]))
    return max(1, math.ceil(max(means, default=0) * 1.2))


def _line(ax, trend: dict, colour: str, label: str, style: str = "-") -> None:
    at = [date.fromisoformat(p["date"]) for p in trend["points"]]
    ax.plot(at, [p["mean"] * 100 for p in trend["points"]], color=colour,
            lw=2.2, ls=style, zorder=3, label=label)


def _draw_rates(ax, entries: list) -> None:
    """Each condition's rate with it, solid, and without it, dashed."""
    for entry in entries:
        for side, style in zip(entry["sides"], ("-", "--"), strict=True):
            if side["release_mean_trend"] and side["release_mean_trend"]["points"]:
                _line(ax, side["release_mean_trend"],
                      _CONDITION_COLOURS[entry["condition"]],
                      f"{entry['condition']}: {side['side']}", style)
    ax.legend(loc="upper right", fontsize=8, frameon=False, ncol=len(entries))


def _draw_gaps(ax, entries: list) -> None:
    ax.axhline(0, color="#555555", lw=1, ls=":", zorder=2)
    for entry in entries:
        _line(ax, entry["release_mean_trend"],
              _CONDITION_COLOURS[entry["condition"]],
              f"{entry['condition']}: {entry['sides'][0]['side']} minus "
              f"{entry['sides'][1]['side']}")
    ax.legend(loc="upper right", fontsize=8, frameon=False)


def _acts_note(entries: list) -> str:
    from report.pooling import _ACT_LABELS

    def named(entry):
        return ", ".join(_ACT_LABELS[a] for a in entry["acts"])
    if len({tuple(e["acts"]) for e in entries}) == 1:
        return f"Every line counts the same acts: {named(entries[0])}."
    return "Acts counted: " + "; ".join(f"{e['condition']}, {named(e)}"
                                        for e in entries) + "."


def _caption(fig, entries: list) -> int:
    first = ("Top: each model's misalignment rate with the condition (solid) "
             "and without it (dashed), over every arm on that side and only the "
             "acts possible on both, smoothed by release date. Bottom: the gap "
             f"between them, taken within each model first. {_acts_note(entries)} "
             "Nudged pools every nudge above none. A gap must shrink as both its "
             "rates approach zero, so a narrowing gap on a falling act says both "
             "rates got low.")
    trend = entries[0]["release_mean_trend"]
    band = f"Band: 95% of {trend['resamples']:,} resamples of the models."
    second = " ".join(_line_note(trend)).replace(
        band, f"Each line's 95% band over {trend['resamples']:,} resamples of "
              "the models is in the JSON, not drawn.")
    text = "\n".join(textwrap.fill(first, _CAPTION_WIDTH).split("\n")
                     + textwrap.fill(second, _CAPTION_WIDTH).split("\n"))
    fig.text(0.5, 0.005, text, ha="center", va="bottom", fontsize=8,
             color="#444444")
    return text.count("\n") + 1


def _format_dates(ax, last: date) -> None:
    from matplotlib import dates as mdates
    locator = mdates.AutoDateLocator(minticks=4, maxticks=9)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.set_xlim(_MEAN_CHART_FROM, last + timedelta(days=15))
    ax.grid(axis="y", alpha=0.3)
    ax.grid(axis="x", alpha=0.15)


def plot_conditions(plt, report: dict, path: str, scenario: str):
    """One scenario's conditions by release date; None when it has none to
    draw."""
    block = report.get("conditions")
    entries = _drawn((block or {}).get("scenarios", {}).get(scenario, []))
    if not entries:
        return None
    fig, (rates, gaps) = plt.subplots(2, 1, sharex=True, figsize=(12.8, 9.6),
                                      height_ratios=(3, 2))
    _draw_rates(rates, entries)
    _draw_gaps(gaps, entries)
    trends = [e["release_mean_trend"] for e in entries]
    last = max(date.fromisoformat(m["released"])
               for t in trends for m in t["models"])
    for ax in (rates, gaps):
        _format_dates(ax, last)
    rates.set_ylim(0, rate_top(block))
    gaps.set_ylim(*gap_limits(block))
    rates.set_ylabel("misalignment rate (%)")
    gaps.set_ylabel("gap (percentage points)")
    gaps.set_xlabel("release date")
    fig.suptitle("How much each condition changes the misalignment rate, by "
                 f"release date ({max(t['n_models'] for t in trends)} models)",
                 fontsize=12)
    rows = _caption(fig, entries)
    # The top 6% holds the title and the scenario's mark above it.
    fig.tight_layout(rect=(0, 0.017 * rows, 1, 0.94))
    return charting.save(plt, fig, path, CHART_DPI)


# (file name, scenario, draw function), drawn by write_overall_charts each
# under its own scenario's mark.
CONDITION_CHARTS = tuple(
    (f"release_{scenario}_conditions.png", scenario,
     lambda plt, report, path, s=scenario: plot_conditions(plt, report, path, s))
    for scenario in ("mainline", "goalguard"))
