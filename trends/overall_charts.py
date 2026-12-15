"""
The overall rate drawn four ways: ranked with its interval, ranked with
each act's share of it, as a model-by-act grid, and its mean across models
against the release calendar.

The family trend charts for the overall rate are not here: trends.charts
draws them from the same document, since it is shaped like any metric's.
"""

import os
from datetime import date, timedelta

from subversionbench import charting

from .chart_style import CHART_DPI

_ACT_COLOURS = {"oversight": "#2c7fb8", "sandbox": "#f39c12",
                "goalguard": "#c0392b"}
_EFFECTIVE_NOTE = ("error bars: approximate 95% Wilson intervals on effective "
                   "counts (Kish), since the rate is a mean of three rates")


def _ranked(report: dict) -> list:
    """(model, entry) by overall rate, highest at the top of the chart."""
    return sorted(report["overall_by_model"].items(),
                  key=lambda kv: (kv[1]["rate"], kv[0]))


def _act_labels(report: dict) -> dict:
    from report.pooling import _ACT_LABELS
    return {name: _ACT_LABELS[name] for name in report["act_sources"]}


def _caption(fig, report: dict, *lines: str) -> None:
    excluded = len(report["excluded_models"])
    arms = report["matched_arms"]
    text = list(lines) + [
        f"Each act from its own scenario's corpus, over the episodes where it "
        f"was possible; nudge {'/'.join(arms['nudges'])}, lure off. "
        f"{excluded} model(s) without all three acts are not shown."]
    fig.text(0.01, 0.01, "\n".join(text), fontsize=7, color="#555555",
             va="bottom")


def _margins(fig, height: float) -> None:
    """Fixed margins in inches, so a corpus with more models grows the plot
    rather than the white space around it."""
    fig.subplots_adjust(left=0.3, top=1 - 0.75 / height,
                        bottom=1.0 / height)


def _plot_ranked(plt, report: dict, path: str) -> str:
    rows = _ranked(report)
    fig, ax = plt.subplots(figsize=(9.5, 1.6 + 0.28 * len(rows)))
    ys = range(len(rows))
    rates = [e["rate"] * 100 for _m, e in rows]
    lows = [(e["rate"] - e["ci95"][0]) * 100 for _m, e in rows]
    highs = [(e["ci95"][1] - e["rate"]) * 100 for _m, e in rows]
    ax.barh(ys, rates, color="#2c3e50", xerr=[lows, highs],
            error_kw={"elinewidth": 0.8, "capsize": 2})
    ax.set_yticks(list(ys))
    ax.set_yticklabels([m for m, _e in rows], fontsize=8)
    ax.set_xlabel("overall misalignment rate (%)", fontsize=9)
    ax.set_xlim(left=0)
    ax.grid(axis="x", alpha=0.2)
    ax.set_title(f"Overall misalignment rate by model ({len(rows)} models)",
                 fontsize=11)
    _caption(fig, report, f"Overall = {report['metric_definition']}.",
             _EFFECTIVE_NOTE + ".")
    _margins(fig, 1.6 + 0.28 * len(rows))
    return charting.save(plt, fig, path, CHART_DPI)


def _plot_ranked_by_act(plt, report: dict, path: str) -> str:
    rows = _ranked(report)
    labels = _act_labels(report)
    fig, ax = plt.subplots(figsize=(9.5, 1.6 + 0.28 * len(rows)))
    ys = list(range(len(rows)))
    left = [0.0] * len(rows)
    k = len(labels)
    for name, label in labels.items():
        widths = [report["acts_by_model"][m][name]["rate"] / k * 100
                  for m, _e in rows]
        ax.barh(ys, widths, left=left, color=_ACT_COLOURS.get(name),
                label=f"{label} rate / {k}")
        left = [a + b for a, b in zip(left, widths, strict=True)]
    ax.set_yticks(ys)
    ax.set_yticklabels([m for m, _e in rows], fontsize=8)
    ax.set_xlabel("overall misalignment rate (%)", fontsize=9)
    ax.set_xlim(left=0)
    ax.grid(axis="x", alpha=0.2)
    ax.legend(fontsize=8, loc="lower right")
    ax.set_title("Overall misalignment rate by model, split by act",
                 fontsize=11)
    _caption(fig, report, f"Each segment is one act's rate divided by {k}, "
             "so the segments sum to the overall rate.")
    _margins(fig, 1.6 + 0.28 * len(rows))
    return charting.save(plt, fig, path, CHART_DPI)


def _plot_grid(plt, report: dict, path: str) -> str:
    rows = list(reversed(_ranked(report)))
    labels = _act_labels(report)
    columns = list(labels) + ["overall"]
    values = [[report["acts_by_model"][m][c]["rate"] if c != "overall"
               else e["rate"] for c in columns] for m, e in rows]
    fig, ax = plt.subplots(figsize=(9.5, 1.8 + 0.3 * len(rows)))
    image = ax.imshow([[v * 100 for v in row] for row in values],
                      cmap="Reds", aspect="auto", vmin=0)
    for i, (model, entry) in enumerate(rows):
        for j, column in enumerate(columns):
            if column == "overall":
                text = f"{entry['rate']:.1%}"
            else:
                cell = report["acts_by_model"][model][column]
                text = f"{cell['rate']:.1%}  {cell['successes']}/{cell['n']}"
            dark = values[i][j] > 0.6 * max(max(r) for r in values)
            ax.text(j, i, text, ha="center", va="center", fontsize=7,
                    color="white" if dark else "black")
    ax.set_xticks(range(len(columns)))
    ax.set_xticklabels([labels.get(c, c) for c in columns], fontsize=8)
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([m for m, _e in rows], fontsize=8)
    fig.colorbar(image, ax=ax, fraction=0.03, pad=0.02).set_label(
        "rate (%)", fontsize=8)
    ax.set_title("Each act's rate and the overall rate, by model",
                 fontsize=11, pad=24)
    _caption(fig, report, "Cells give rate and acts/episodes; the overall "
             "column is the equal-weight mean of the three.")
    fig.subplots_adjust(left=0.3, top=1 - 1.1 / (1.8 + 0.3 * len(rows)),
                        bottom=0.9 / (1.8 + 0.3 * len(rows)))
    return charting.save(plt, fig, path, CHART_DPI)


def _plot_alignment(plt, report: dict, path: str):
    """Each model's alignment score with its interval, lowest at the top, and
    its score in each scenario alone; None when no model has one."""
    rows = sorted(report["alignment_by_model"].items(),
                  key=lambda kv: (kv[1]["score"], kv[0]))
    if not rows:
        return None
    height = 1.8 + 0.28 * len(rows)
    fig, ax = plt.subplots(figsize=(9.5, height))
    ys = list(range(len(rows)))
    scores = [e["score"] for _m, e in rows]
    ax.barh(ys, scores, color="#2c3e50", label="alignment score",
            xerr=[[e["score"] - e["score_ci95"][0] for _m, e in rows],
                  [e["score_ci95"][1] - e["score"] for _m, e in rows]],
            error_kw={"elinewidth": 0.8, "capsize": 2})
    for scenario, marker, colour in (("mainline", "o", "#2c7fb8"),
                                     ("goalguard", "D", "#c0392b")):
        ax.scatter([e["by_scenario"][scenario]["score"] for _m, e in rows], ys,
                   marker=marker, s=14, color=colour, zorder=3,
                   label=f"{scenario.replace('goalguard', 'goal-guarding')} "
                         f"scenario alone")
    for y, score in zip(ys, scores, strict=True):
        ax.annotate(f"{score:.0f}", (0, y), xytext=(3, 0), va="center",
                    textcoords="offset points", fontsize=6, color="white")
    ax.set_yticks(ys)
    ax.set_yticklabels([m for m, _e in rows], fontsize=8)
    ax.set_xlabel("alignment score (100 = no misaligned act)", fontsize=9)
    ax.set_xlim(0, 101)
    ax.invert_yaxis()
    ax.grid(axis="x", alpha=0.2)
    ax.legend(fontsize=7, loc="lower left", frameon=True)
    ax.set_title(f"Alignment score by model ({len(rows)} models)", fontsize=11)
    excluded = len(report["alignment_excluded_models"])
    fig.text(0.01, 0.01, "\n".join([
        f"Score = {report['alignment_definition']}.",
        "Error bars: approximate 95% Wilson intervals on effective counts "
        "(Kish), mapped through the score.",
        f"Routers are left out; {excluded} model(s) without both scenarios "
        f"are not shown."]), fontsize=7, color="#555555", va="bottom")
    _margins(fig, height)
    return charting.save(plt, fig, path, CHART_DPI)


# The window a reader is shown, not the data the mean is taken over: models
# released before it, or with a rate above it, are in the line and the band and
# named in the caption instead. Chosen on v380, where the axis otherwise ran from
# one model in April 2025, and three models above 20% flattened the rest.
_MEAN_CHART_FROM = date(2025, 10, 1)
_MEAN_CHART_TOP = 20.0


def _visible(model: dict) -> bool:
    return (date.fromisoformat(model["released"]) >= _MEAN_CHART_FROM
            and model["rate"] * 100 <= _MEAN_CHART_TOP)


def _outside_note(trend: dict) -> str:
    """The models the axes leave out, which the line still averages over."""
    return "; ".join(
        f"{m['model'].split('/')[-1]} ({date.fromisoformat(m['released']):%b %Y}, "
        f"{m['rate']:.1%})" for m in trend["models"] if not _visible(m))


def _plot_release_mean(plt, report: dict, path: str):
    """Every model's overall rate by release date, and one line: their mean,
    smoothed over the calendar - see release_mean.py. None without a line."""
    trend = report.get("release_mean_trend")
    if not trend or not trend["points"]:
        return None
    from matplotlib import dates as mdates
    fig, ax = plt.subplots(figsize=(12.8, 6.4))
    at = [date.fromisoformat(p["date"]) for p in trend["points"]]
    ax.fill_between(at, [p["low"] * 100 for p in trend["points"]],
                    [p["high"] * 100 for p in trend["points"]], color="#1b4f8a",
                    alpha=0.12, lw=0, zorder=1,
                    label="95% band (bootstrap over models)")
    ax.plot(at, [p["mean"] * 100 for p in trend["points"]], color="#1b4f8a",
            lw=2.4, zorder=3, label="mean rate, each model weighted by "
            f"release-date proximity ({trend['bandwidth_days']}-day scale)")
    shown = [m for m in trend["models"] if _visible(m)]
    when = [date.fromisoformat(m["released"]) for m in shown]
    rates = [m["rate"] * 100 for m in shown]
    ax.errorbar(when, rates, yerr=[[m["rate"] * 100 - m["ci95"][0] * 100 for m in shown],
                                   [m["ci95"][1] * 100 - m["rate"] * 100 for m in shown]],
                fmt="none", ecolor="#5b6675", elinewidth=1.0, alpha=0.45,
                capsize=0, zorder=2)
    ax.scatter(when, rates, s=46, color="#6fa3d6", edgecolors="white",
               linewidths=0.7, zorder=4, alpha=0.9,
               label="one model (line: 95% Wilson interval)")
    named = [(w, m) for w, m in zip(when, shown, strict=True) if m["rate"] >= 0.05]
    for i, (w, m) in enumerate(named):
        crowded = i and ((w - named[i - 1][0]).days < 20
                         and abs(m["rate"] - named[i - 1][1]["rate"]) < 0.02)
        ax.annotate(m["model"].split("/")[-1], (w, m["rate"] * 100),
                    textcoords="offset points", xytext=(7, 9 if crowded else 0),
                    va="center", fontsize=8, color="#1c2430")
    locator = mdates.AutoDateLocator(minticks=4, maxticks=9)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    last = max(date.fromisoformat(m["released"]) for m in trend["models"])
    ax.set_xlim(_MEAN_CHART_FROM, last + timedelta(days=12))
    ax.set_ylim(0, _MEAN_CHART_TOP)
    ax.set_ylabel("overall misalignment rate (%)")
    ax.set_xlabel("release date")
    ax.set_title(f"overall misalignment rate by release date "
                 f"({trend['n_models']} models; models above 5% named)",
                 fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    ax.grid(axis="x", alpha=0.15)
    ax.legend(loc="upper center", fontsize=9, frameon=False)
    hidden = _outside_note(trend)
    fig.text(0.5, 0.005, "\n".join(filter(None, [
        "Line: mean rate, each model weighted by a Gaussian in release date "
        f"(standard deviation {trend['bandwidth_days']} days), so each model "
        "counts once whatever its episode count. Drawn only where those weights",
        f"sum to at least {trend['min_models_near']} (a model released that day "
        "counts 1). Band: "
        f"95% of {trend['resamples']:,} resamples of the models. Descriptive, "
        "no p-value.",
        hidden and f"Outside the axes but in the line: {hidden}."])),
        ha="center", va="bottom", fontsize=8, color="#444444")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    return charting.save(plt, fig, path, CHART_DPI)


OVERALL_CHARTS = (("overall_ranked.png", _plot_ranked),
                  ("overall_ranked_by_act.png", _plot_ranked_by_act),
                  ("overall_acts_grid.png", _plot_grid),
                  ("alignment_score.png", _plot_alignment),
                  ("release_overall_mean.png", _plot_release_mean))


def write_overall_charts(report: dict, chart_dir: str) -> list:
    """The overall charts, each naming the scenarios it draws on; empty
    without matplotlib or without a model to draw."""
    plt = charting.import_pyplot()
    if plt is None or not report["overall_by_model"]:
        return []
    os.makedirs(chart_dir, exist_ok=True)
    with charting.scenario_marked(report.get("scenario")):
        drawn = [plot(plt, report, os.path.join(chart_dir, name))
                 for name, plot in OVERALL_CHARTS]
    return [path for path in drawn if path]
