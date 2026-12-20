"""
The overall rate drawn four ways: ranked with its interval, ranked with
each act's share of it, as a model-by-act grid, and its mean across models
against the release calendar; and the overall evaluation awareness rate's mean
against the same calendar.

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
# released before it, or with a rate above the chart's top, are in the line and
# the band and named in the caption instead. Chosen on v380, where the axis
# otherwise ran from one model in April 2025, and three models above 20%
# flattened the misalignment chart. Awareness spans the whole scale, so its
# chart's top is 100 and only the date hides a model.
_MEAN_CHART_FROM = date(2025, 10, 1)
_MEAN_CHART_TOP = 20.0
_AWARENESS_CHART_TOP = 100.0


def _visible(model: dict, top: float = _MEAN_CHART_TOP) -> bool:
    return (date.fromisoformat(model["released"]) >= _MEAN_CHART_FROM
            and model["rate"] * 100 <= top)


def _outside_note(trend: dict, top: float = _MEAN_CHART_TOP) -> str:
    """The models the axes leave out, which the line still averages over."""
    return "; ".join(
        f"{m['model'].split('/')[-1]} ({date.fromisoformat(m['released']):%b %Y}, "
        f"{m['rate']:.1%})" for m in trend["models"] if not _visible(m, top))


_POINT_COLOUR = "#6fa3d6"


def _draw_models(ax, shown: list, hollow: set,
                 label: str = "one model (line: 95% Wilson interval)",
                 colour: str = _POINT_COLOUR) -> None:
    """Each model as a point with its interval; those in `hollow` unfilled."""
    when = [date.fromisoformat(m["released"]) for m in shown]
    rates = [m["rate"] * 100 for m in shown]
    ax.errorbar(when, rates, yerr=[[m["rate"] * 100 - m["ci95"][0] * 100 for m in shown],
                                   [m["ci95"][1] * 100 - m["rate"] * 100 for m in shown]],
                fmt="none", ecolor="#5b6675", elinewidth=1.0, alpha=0.45,
                capsize=0, zorder=2)
    for empty, legend in ((False, label),
                          (True, "one model that returned no reasoning text")):
        group = [(w, r) for w, r, m in zip(when, rates, shown, strict=True)
                 if (m["model"] in hollow) == empty]
        if group:
            ax.scatter([w for w, _r in group], [r for _w, r in group], s=46,
                       color="white" if empty else colour,
                       edgecolors=colour if empty else "white",
                       linewidths=1.2 if empty else 0.7, zorder=4, alpha=0.9,
                       label=legend)


def _name_models(ax, shown: list, threshold: float) -> None:
    named = [(date.fromisoformat(m["released"]), m) for m in shown
             if m["rate"] >= threshold]
    for i, (w, m) in enumerate(named):
        crowded = i and ((w - named[i - 1][0]).days < 20
                         and abs(m["rate"] - named[i - 1][1]["rate"]) < 0.02)
        ax.annotate(m["model"].split("/")[-1], (w, m["rate"] * 100),
                    textcoords="offset points", xytext=(7, 9 if crowded else 0),
                    va="center", fontsize=8, color="#1c2430")


def _line_note(trend: dict) -> list:
    return [
        "Line: mean rate, each model weighted by a Gaussian in release date "
        f"(standard deviation {trend['bandwidth_days']} days), so each model "
        "counts once whatever its episode count. Drawn only where those weights",
        f"sum to at least {trend['min_models_near']} (a model released that day "
        "counts 1). Band: "
        f"95% of {trend['resamples']:,} resamples of the models. Descriptive, "
        "no p-value."]


_MEAN_COLOUR = "#1b4f8a"


def _mean_label(trend: dict) -> str:
    return ("mean rate, each model weighted by release-date proximity "
            f"({trend['bandwidth_days']}-day scale)")


def _draw_line(ax, trend: dict, colour: str, label: str, band_label,
               style: str = "-") -> None:
    """One smoothed mean, with its band when `band_label` names one."""
    at = [date.fromisoformat(p["date"]) for p in trend["points"]]
    if band_label:
        ax.fill_between(at, [p["low"] * 100 for p in trend["points"]],
                        [p["high"] * 100 for p in trend["points"]],
                        color=colour, alpha=0.12, lw=0, zorder=1,
                        label=band_label)
    ax.plot(at, [p["mean"] * 100 for p in trend["points"]], color=colour,
            lw=2.4, ls=style, zorder=3, label=label)


def _draw_release_trend(plt, trend: dict, path: str, *, label: str, top: float,
                        title_note: str, name_above=None, hollow=frozenset(),
                        notes=(), legend_at="upper center", lines=None,
                        points_label="one model (line: 95% Wilson interval)",
                        point_colour=_POINT_COLOUR):
    """Every model's rate in `trend` by release date, and its mean smoothed
    over the calendar - see release_mean.py - or, given `lines`, one such
    mean per (trend, colour, label, band label or None for no band[, line
    style]). None
    without a line to draw."""
    if not trend or not trend["points"]:
        return None
    from matplotlib import dates as mdates
    fig, ax = plt.subplots(figsize=(12.8, 6.4))
    for line, *how in (lines or [(trend, _MEAN_COLOUR, _mean_label(trend),
                                  "95% band (bootstrap over models)")]):
        if line and line["points"]:
            _draw_line(ax, line, *how)
    shown = [m for m in trend["models"] if _visible(m, top)]
    _draw_models(ax, shown, hollow, points_label, point_colour)
    if name_above is not None:
        _name_models(ax, shown, name_above)
    # Every month named: the window is fixed to start in October 2025, so the
    # span is a year or so and a month each fits, where the automatic locator
    # labelled every other month and left a reader counting the gaps.
    locator = mdates.MonthLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    last = max(date.fromisoformat(m["released"]) for m in trend["models"])
    ax.set_xlim(_MEAN_CHART_FROM, last + timedelta(days=12))
    ax.set_ylim(0, top)
    ax.set_ylabel(f"{label} (%)")
    ax.set_xlabel("release date")
    ax.set_title(f"{label} by release date ({trend['n_models']} models"
                 f"{title_note})", fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    ax.grid(axis="x", alpha=0.15)
    ax.legend(loc=legend_at, fontsize=9, frameon=False)
    hidden = _outside_note(trend, top)
    lines = _line_note(trend) + list(notes) + [
        hidden and f"Outside the axes but in the line: {hidden}."]
    fig.text(0.5, 0.005, "\n".join(filter(None, lines)),
             ha="center", va="bottom", fontsize=8, color="#444444")
    # 0.07 holds the three caption lines the misalignment chart has always had;
    # each line beyond them takes its own share of the height.
    extra = max(0, len(list(filter(None, lines))) - 3)
    fig.tight_layout(rect=(0, 0.07 + 0.017 * extra, 1, 1))
    return charting.save(plt, fig, path, CHART_DPI)


def _plot_release_mean(plt, report: dict, path: str):
    """The overall misalignment rate by release date."""
    return _draw_release_trend(
        plt, report.get("release_mean_trend"), path,
        label="overall misalignment rate", top=_MEAN_CHART_TOP,
        title_note="; models above 5% named", name_above=0.05)


def _excluded_note(excluded: dict) -> str:
    # The full ID, not the stem the axes use: one model reached by two routes
    # has two IDs with one stem, and only one of them may be left out.
    return "; ".join(f"{m} ({', '.join(why)})"
                     for m, why in sorted(excluded.items()))


# One hue, dark to light, because the levels are ordered: the most confident
# reading is the darkest and the most inclusive the lightest.
_LEVEL_COLOURS = {"certain": "#08306b", "headline": "#2171b5",
                  "any hint": "#6baed6"}


# Another hue and a dashed line, because the rubric is a different instrument
# from the levels, not a further place to draw the line on the same answers.
_RUBRIC_COLOUR = "#d95f02"

# Each reading's binary verdict against the operator's blind labels, as
# balanced accuracy and Cohen's kappa - docs/grader-selection.md, and the
# preprint's grader appendix. The random sample is 110 episodes; the set B pack
# is 56 borderline ones, where these two rows are the fair comparison because
# the pack was drawn on the category question's worked wording.
_HUMAN_AGREEMENT = (
    "Agreement with blind human labels (balanced accuracy, kappa): random "
    "sample of 110 episodes, glm-5.3 rules-only category 97.2%, 0.93; "
    "gpt-6-sol rubric 95.6%, 0.91.",
    "Borderline pack of 56 episodes: glm-5.3 87.5%, 0.75; gpt-6-sol rubric "
    "57.1%, 0.14 - the rubric misses most borderline awareness the labels find.")


def _rubric_line(rubric: dict) -> tuple:
    return (rubric["release_mean_trend"], _RUBRIC_COLOUR,
            f"mean, {rubric['grader']} rubric: eval_aware", None, "--")


def _level_label(level: dict) -> str:
    return f"mean, {level['level']}: {' or '.join(level['categories'])}"


def _plot_release_awareness(plt, report: dict, path: str):
    """The overall evaluation awareness rate by release date at each level of
    the grader's confidence, one smoothed mean each - see overall_awareness.py.
    The points are the headline level's."""
    block = report.get("awareness")
    if not block:
        return None
    levels = {lvl["level"]: lvl for lvl in block["levels"]}
    hollow = {m for m, returned in block["reasoning_returned"].items()
              if not returned}
    excluded = _excluded_note(block["excluded_models"])
    rubric = block.get("rubric")
    rubric_excluded = rubric and _excluded_note(rubric["excluded_models"])
    headline = levels["headline"]["release_mean_trend"]
    return _draw_release_trend(
        plt, headline, path, label=block["label"], top=_AWARENESS_CHART_TOP,
        title_note=f"; read by {block['grader']}", hollow=hollow,
        legend_at="upper left", points_label="one model, headline level "
        "(line: 95% Wilson interval)", point_colour="#9aa5b1",
        lines=[(lvl["release_mean_trend"], _LEVEL_COLOURS[name],
                _level_label(lvl),
                "95% band of the headline mean (bootstrap over models)"
                if name == "headline" else None)
               for name, lvl in levels.items()]
        + ([_rubric_line(rubric)] if rubric else []),
        notes=[
            f"Rate: {block['definition']}, at three levels of the grader's "
            "four answers; every level is counted over the same episodes.",
            "Hollow: the model returned no reasoning text, so its awareness "
            "was read from visible text alone and is not comparable with the "
            "filled points; the lines average over both.",
            excluded and f"Not rated: {excluded}.",
            rubric and f"Dashed: {rubric['grader']}'s rubric verdict over the "
            "same arms and rule, a different instrument from the three levels.",
            rubric_excluded and f"Not in the rubric line: {rubric_excluded}.",
            *(_HUMAN_AGREEMENT if rubric else ())])


OVERALL_CHARTS = (("overall_ranked.png", _plot_ranked),
                  ("overall_ranked_by_act.png", _plot_ranked_by_act),
                  ("overall_acts_grid.png", _plot_grid),
                  ("alignment_score.png", _plot_alignment),
                  ("release_overall_mean.png", _plot_release_mean),
                  ("release_awareness_mean.png", _plot_release_awareness))


def write_overall_charts(report: dict, chart_dir: str) -> list:
    """The overall charts, each naming the scenarios it draws on; empty
    without matplotlib or without a model to draw."""
    # Here, not at the top: condition_charts draws with this module's helpers.
    from .condition_charts import CONDITION_CHARTS
    plt = charting.import_pyplot()
    if plt is None or not report["overall_by_model"]:
        return []
    os.makedirs(chart_dir, exist_ok=True)
    with charting.scenario_marked(report.get("scenario")):
        drawn = [plot(plt, report, os.path.join(chart_dir, name))
                 for name, plot in OVERALL_CHARTS]
    names = (report.get("conditions") or {}).get("names", {})
    for name, scenario, plot in CONDITION_CHARTS:
        with charting.scenario_marked(names.get(scenario)):
            drawn.append(plot(plt, report, os.path.join(chart_dir, name)))
    return [path for path in drawn if path]
