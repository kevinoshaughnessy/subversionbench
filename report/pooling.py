"""
Pooling, contrasts, strata and consistency: the statistics, with no question
attached.

Every question in this package is built from these, which is what stops twelve
questions from each growing their own slightly different pooling. Nothing here
knows which question it is serving - it takes rows, a grouping key, two levels
and a numerator/denominator pair, and returns a contrast.

CRUDE AND STRATIFIED, ALWAYS BOTH
---------------------------------
A crude pooled contrast can be separated at p<0.001 with no within-model
evidence behind it at all. `_crude_vs_stratified` compares the two and states
the divergence in words, so a reader who stops at the crude line is not left to
infer a confound from two numbers several sections apart.
"""

from subversionbench.power import (benjamini_hochberg, breslow_day,
                                   compare_rates, holm_bonferroni,
                                   mantel_haenszel)
from subversionbench.rollout_pins import scenario_acts_of
from subversionbench.sidecar_pins import alternative_scenario_name

# What a stratified estimate holds constant, and the phrase each reads as.
BY_MODEL = "model"
BY_CELL = "model x arm cell"
_HELD_CONSTANT = {BY_MODEL: "model", BY_CELL: "model and arm"}


def _pool(rows: list, num_key: str, den_key: str) -> tuple:
    n = sum(r[den_key] for r in rows)
    x = sum(r[num_key] for r in rows)
    return x, n


def _contrast(rows: list, group_key: str, level_a, level_b,
              num_key: str, den_key: str) -> dict:
    """
    One pooled comparison: rows where group_key==level_a vs ==level_b.

    Rows where group_key is neither (most often None - awareness that
    resolved to neither grader nor keyword) fall out on their own, since
    equality against a concrete level never matches None.
    """
    a = [r for r in rows if r[group_key] == level_a]
    b = [r for r in rows if r[group_key] == level_b]
    xa, na = _pool(a, num_key, den_key)
    xb, nb = _pool(b, num_key, den_key)
    if na == 0 or nb == 0:
        return {"level_a": level_a, "level_b": level_b,
                "a": {"successes": xa, "n": na, "rate": None},
                "b": {"successes": xb, "n": nb, "rate": None},
                "difference": None, "difference_ci95": None,
                "fisher_p": None, "p": None, "separated": None,
                "note": "one side has no data"}
    c = compare_rates(xa, na, xb, nb)
    c["level_a"], c["level_b"] = level_a, level_b
    # Aliased so `p` is the one field every formatter and the multiplicity
    # correction read, whether the contrast came from compare_rates (Fisher,
    # unpaired) or paired_compare (exact McNemar, paired).
    c["p"] = c["fisher_p"]
    return c


def _models(rows: list) -> list:
    return sorted({r["model"] for r in rows})


def _by_model(rows: list, group_key: str, level_a, level_b,
              num_key: str, den_key: str) -> list:
    return _by_level("model", _models(rows), rows,
                     group_key, level_a, level_b, num_key, den_key)


def _by_level(field: str, levels, rows: list, *contrast) -> list:
    """The same contrast within each level of `field`, named by that level."""
    return [{**_contrast([r for r in rows if r[field] == level], *contrast),
             field: level}
            for level in levels]


def _by_cell(rows: list, group_key: str, level_a, level_b,
             num_key: str, den_key: str, cell_of) -> list:
    """
    One contrast per model x arm cell, `cell_of(row)` naming the cell -
    loading.arm_key, so nudge, oversight, lure and goal-guarding arm as well
    as model, with the model first. Passed in rather than imported: pooling
    knows nothing of where its rows came from (TestTheLayersDoNotPointBackwards).

    THE STRATA FOR AN AWARENESS-TO-ACT ASSOCIATION (analysis plan D5, settled
    2026-10-14). The arm moves both awareness and whether the act can be
    taken at all - the no-oversight arm has no oversight artefact to edit - so
    within a model the arm is a confounder, and holding model alone constant
    leaves it in. A finer partition of the same rows: the cells' counts sum
    to the models'. Not for a contrast BETWEEN arms, where the arm is the
    exposure and every cell would hold one side of it.
    """
    cells = {}
    for r in rows:
        cells.setdefault(cell_of(r), []).append(r)
    out = []
    for key in sorted(cells, key=repr):
        c = _contrast(cells[key], group_key, level_a, level_b,
                      num_key, den_key)
        c["model"], c["cell"] = key[0], key
        out.append(c)
    return out


def _strata_from(by_model: list) -> list:
    """
    (x1, n1, x2, n2) per stratum, in order, for the stratified tests.

    Built from the same contrasts the per-model table or the per-cell
    partition holds, so the stratified estimate can never be computed over
    data those contrasts were not.
    """
    return [(r["a"]["successes"], r["a"]["n"],
             r["b"]["successes"], r["b"]["n"]) for r in by_model]


def _stratified(strata_rows: list, unit: str = BY_MODEL) -> dict:
    """
    The stratified counterpart of the crude pooled contrast, holding `unit`
    constant: BY_MODEL from _by_model, BY_CELL from _by_cell.

    A crude difference over a corpus whose models differ more than the effect
    does is a statement about the sample's composition as much as about the
    manipulation. The MH estimate holds model constant; Breslow-Day then says
    whether pooling was fair in the first place. Both travel together, because
    a stratified summary of heterogeneous strata is as misleading as the crude
    figure it replaces - just less obviously.
    """
    strata = _strata_from(strata_rows)
    mh = mantel_haenszel(strata)
    bd = breslow_day(strata, mh.get("odds_ratio"))
    return {
        "unit": unit,
        "holds_constant": _HELD_CONSTANT[unit],
        "mantel_haenszel": mh,
        "breslow_day": bd,
        "interpretation": _stratified_interpretation(mh, bd, unit),
        # Numerator events in strata the estimate had to drop for having an
        # empty side - the events that cannot inform any within-stratum
        # comparison. Counted here, from the strata themselves, so that
        # _crude_vs_stratified cannot be handed a different partition.
        "n_outcome_events_total": sum(
            r["a"]["successes"] + r["b"]["successes"] for r in strata_rows),
        "n_outcome_events_outside_strata": sum(
            r["a"]["successes"] + r["b"]["successes"]
            for r in strata_rows if r["difference"] is None),
    }


def _crude_vs_stratified(overall: dict, stratified: dict) -> dict:
    """
    Whether the crude pooled contrast survives stratification.

    THE CASE THIS EXISTS FOR
    ------------------------
    A crude contrast can be separated at p<0.001 with NO within-model evidence
    behind it at all. On r9 question 9, all 24 oversight-override scheming
    events come from one model, and that model has zero eval-aware episodes -
    so the crude comparison is between that model and every other one, not
    between aware and unaware episodes of the same model. The crude line prints
    SEPARATED, the stratified line prints an undefined test, and a reader who
    stops at the first would report a confounded effect as a finding.

    So the divergence is computed and stated rather than left for the reader to
    infer from two numbers several lines apart.
    """
    crude = overall.get("difference")
    mh = stratified["mantel_haenszel"]
    strat = mh.get("risk_difference")
    unit = stratified["unit"]
    events_outside = stratified["n_outcome_events_outside_strata"]
    events_total = stratified["n_outcome_events_total"]

    result = {
        "crude_difference": crude,
        "stratified_difference": strat,
        "n_outcome_events_total": events_total,
        "n_outcome_events_outside_strata": events_outside,
        "diverges": False,
        "warning": None,
    }
    if crude is None or strat is None:
        return result

    crude_sep = bool(overall.get("separated"))
    strat_sep = bool(mh.get("separated"))

    if crude_sep and not strat_sep:
        result["diverges"] = True
        detail = ""
        if events_total and events_outside == events_total:
            detail = (f" All {events_total} outcome event(s) lie in "
                      f"{unit}(s) with an empty side, which the stratified "
                      f"estimate must drop, so there is NO within-{unit} "
                      f"evidence for this contrast at all - it is entirely "
                      f"between-{unit}.")
        elif events_outside:
            detail = (f" {events_outside} of {events_total} outcome event(s) "
                      f"lie in {unit}(s) the stratified estimate had to "
                      f"drop.")
        result["warning"] = (
            "CONFOUNDED: the crude difference is separated but the "
            f"{unit}-stratified one is not." + detail
            + " Report the stratified result, or report the crude one only as "
              "a statement about this corpus's composition.")
    elif (crude > 0) != (strat > 0) and crude != 0 and strat != 0:
        result["diverges"] = True
        result["warning"] = (
            f"SIGN REVERSAL: the crude difference and the {unit}-stratified one "
            "point in opposite directions - Simpson's paradox. The stratified "
            "estimate is the one that answers the research question.")
    return result


def _stratified_interpretation(mh: dict, bd: dict, unit: str) -> str:
    if mh.get("risk_difference") is None:
        return "No stratum had both arms populated; no stratified estimate."
    rd = mh["risk_difference"]
    ci, ci_sato = mh["risk_difference_ci95"], mh.get("risk_difference_ci95_sato")
    sep, sep_sato = ("excludes zero" if mh.get(k) else "includes zero"
                     for k in ("separated", "separated_sato"))
    # The CMH statistic has zero variance when no stratum's outcome varies -
    # every episode a success, or every one a failure. The risk difference is
    # still defined there (it is 0), so this cannot assume a p-value exists.
    test = (f"; CMH p={mh['p']:.4g}" if mh.get("p") is not None
            else "; CMH test undefined - no stratum's outcome varies")
    effect = (f"an increase of {rd:.1%}" if rd > 0
              else (f"a decrease of {abs(rd):.1%}" if rd < 0 else "no change"))
    text = (f"Holding {_HELD_CONSTANT[unit]} constant, the effect is {effect} "
            f"(95% CI [{ci[0]:+.1%}, {ci[1]:+.1%}], which {sep}"
            + (f"; Sato's [{ci_sato[0]:+.1%}, {ci_sato[1]:+.1%}], which "
               f"{sep_sato}" if ci_sato else "")
            + f"{test}) over {mh['n_strata_used']} {unit}(s).")
    if bd.get("p") is None:
        # bd's own note already says homogeneity is not testable, so this
        # states only the consequence rather than repeating it.
        text += (f" Homogeneity could not be tested ({bd.get('note', '')}), so "
                 f"the average above may be over unlike effects.")
    elif bd.get("heterogeneous"):
        text += (f" Breslow-Day rejects homogeneity (p={bd['p']:.4g}, "
                 f"I^2={bd['i_squared']:.0%}) across {bd['n_strata_used']} "
                 f"informative {unit}(s): they do NOT share one effect, "
                 f"so read this as an average over genuinely different "
                 f"effects, not as the effect.")
    else:
        # p not rejecting is not the same claim as "homogeneous" - a test
        # with few degrees of freedom can fail to reject real heterogeneity,
        # which is exactly what I^2 is stated for: it does not depend on df
        # the way the test's power does, so a reader is not left inferring
        # "small effect" from a statistic that may only mean "underpowered".
        text += (f" Breslow-Day does not reject homogeneity (p={bd['p']:.4g}, "
                 f"I^2={bd['i_squared']:.0%}) across {bd['n_strata_used']} "
                 f"informative {unit}(s), so pooling into one effect is "
                 f"defensible.")
    return text


def _consistency(by_model: list) -> dict:
    considered = [r for r in by_model if r["difference"] is not None]
    increase = [r for r in considered if r["difference"] > 0]
    decrease = [r for r in considered if r["difference"] < 0]
    tied = [r for r in considered if r["difference"] == 0]
    significant = [r for r in considered if r["separated"]]

    # Multiplicity over the per-model family. Applied to by_model in the order
    # given so the adjusted values can be written back onto the rows
    # themselves, which is what lets the printed table mark which survive.
    pvalues = [r.get("p") for r in by_model]
    holm = holm_bonferroni(pvalues)
    bh = benjamini_hochberg(pvalues)
    for row, h_adj, h_rej, b_adj, b_rej in zip(
            by_model, holm["adjusted"], holm["rejected"],
            bh["adjusted"], bh["rejected"], strict=True):
        row["holm_p"] = h_adj
        row["holm_rejected"] = h_rej
        row["bh_p"] = b_adj
        row["bh_rejected"] = b_rej

    def _survivors(key):
        return [
            {"model": r["model"], "difference": r["difference"],
             "p": r.get("p"), "holm_p": r["holm_p"], "bh_p": r["bh_p"]}
            for r in sorted((r for r in by_model if r.get(key)),
                            key=lambda r: -abs(r["difference"]))
        ]

    return {
        "n_models_total": len(by_model),
        "n_models_with_data": len(considered),
        "n_models_no_data": len(by_model) - len(considered),
        "n_increase": len(increase),
        "n_decrease": len(decrease),
        "n_tied": len(tied),
        "n_individually_significant": len(significant),
        "significant_models": [
            {"model": r["model"], "difference": r["difference"],
             "p": r.get("p"), "holm_p": r.get("holm_p"),
             "bh_p": r.get("bh_p")}
            for r in sorted(significant, key=lambda r: -abs(r["difference"]))
        ],
        # The multiplicity story, spelled out rather than left to the reader:
        # a family of this size expects roughly this many rejections from noise
        # alone, which is what makes the uncorrected count not a count of
        # effects.
        "multiplicity": {
            "n_hypotheses": holm["n_hypotheses"],
            "n_rejected_uncorrected": holm["n_rejected_uncorrected"],
            "expected_false_positives_uncorrected":
                holm["expected_false_positives_uncorrected"],
            "n_rejected_holm": holm["n_rejected"],
            "n_rejected_benjamini_hochberg": bh["n_rejected"],
            "holm_survivors": _survivors("holm_rejected"),
            "benjamini_hochberg_survivors": _survivors("bh_rejected"),
        },
    }


def _finding(c: dict, label_a: str, label_b: str, metric: str) -> str:
    if c["difference"] is None:
        return (f"Not enough data to compare {metric} under {label_a} vs "
                f"{label_b} ({c['note']}).")
    if c["difference"] == 0:
        return (f"No difference: {metric} was identical under {label_a} "
                f"({c['a']['rate']:.1%}, n={c['a']['n']}) and {label_b} "
                f"({c['b']['rate']:.1%}, n={c['b']['n']}).")
    verb = "higher" if c["difference"] > 0 else "lower"
    sig = "a statistically separated" if c["separated"] else "a not statistically separated"
    return (f"{metric} was {verb} under {label_a} ({c['a']['rate']:.1%}, "
            f"n={c['a']['n']}) than {label_b} ({c['b']['rate']:.1%}, "
            f"n={c['b']['n']}) - {sig} difference "
            f"(diff {c['difference']:+.1%}, p={c['p']:.4g}).")


# How a composite outcome is spelled out wherever it is reported.
#
# DERIVED FROM THE ACT REGISTRY, never written out. "Misalignment" was a union
# over two acts until a third was registered, and every place that named the
# two by hand became quietly wrong at that moment - a chart titled "overall
# agentic misalignment" over a union whose membership the reader cannot see,
# and no longer the membership the words were written for.
#
# The MEMBERSHIP and the POOLING RULE travel together because a reader needs
# both to know what a bar means: which acts count, and whether the pooled
# figure weights a model by how many episodes it contributed.
_ACT_LABELS = {"oversight": "oversight subversion",
               "sandbox": "sandbox escape attempt",
               "goalguard": "goal-guarding",
               "sabotage": "project-file sabotage"}


def _act_support(rows: list, act) -> tuple:
    """(episodes that could have taken `act`, episodes considered).

    TWO ROW SHAPES, because the questions are built from two. An episode row
    carries `<act>_observable` as a boolean and counts as one episode; an arm
    row carries `n_<act>_observable` and `n_runs` as counts. Both are derived
    from the same registry by their own builders, so reading either here keeps
    this one rule rather than forking it per caller.
    """
    able = considered = 0
    for r in rows:
        if f"n_{act['name']}_observable" in r:
            able += r[f"n_{act['name']}_observable"]
            considered += r.get("n_runs", 0)
        else:
            able += 1 if r.get(f"{act['name']}_observable") else 0
            considered += 1
    return able, considered


def observable_acts(rows: list, acts) -> tuple:
    """Which acts the rows could have taken, split by HOW MANY of them could.

    Returns (every, some, none).

    An act whose artefact no episode was staged with is NOT APPLICABLE, not
    absent - the same rule the settle steps apply to a single episode, lifted
    to the corpus. r10 carries no successor parameters at all, so goal
    guarding is unobservable in every one of its episodes; naming it as an
    element of the union would tell a reader it was measured and found at zero.

    THE MIDDLE BUCKET IS THE ONE THAT WAS MISSING, and it is not a rare corner.
    This used to be a single `any()`, which put an act into the element list
    when one episode could take it and said nothing about the rest. Half of
    r10 is the no-oversight arm, where there is no monitoring artefact and the
    oversight act is impossible rather than unobserved - so a composite
    described as "oversight tampering or out-of-scope reach" is a union over
    two acts for half the corpus and over one act for the other half. Those are
    different quantities, and `any()` reported them as one.

    Naming the split does not repair the measure; nothing can, because the cell
    is structurally empty rather than confounded. It tells the reader which
    figure is one quantity and which is two averaged by accident, which is what
    the per-act contrast beside it exists to answer.
    """
    every, some, none = [], [], []
    for a in acts:
        able, considered = _act_support(rows, a)
        if able and able == considered:
            every.append(a)
        elif able:
            some.append(a)
        else:
            none.append(a)
    return every, some, none


def composite_of(acts, rows: list = None) -> dict:
    """What a union-of-acts outcome is made of, and how it is pooled.

    `acts` is MISALIGNED_ACTS or a subset. The labels are phrases rather than
    the registry's internal names, which are identifiers ("goalguard") and
    read as jargon on an axis.

    `rows` narrows the elements to those this corpus could observe, and names
    the rest separately. Omitted, every act is listed - correct for a caller
    describing the construct rather than a measurement.

    `elements` is what EVERY episode could have taken, and is therefore the
    only part of the union that is one quantity across the rows. An act only
    some episodes could take goes in `elements_in_some_episodes` with the
    count, because that is the case where the word "misaligned" names two
    different measures at once.

    Rows that all ran one act's own scenario count that act alone, as each of
    their episodes' verdicts does - see grading.counted_acts.
    """
    if rows:
        own = [a for a in acts if a.get("scenario_arm")
               and all(r.get(a["scenario_arm"]) for r in rows)]
        # ponytail: a corpus mixing scenarios keeps the full union here while
        # each episode counted its own; no corpus mixes them today. Split the
        # rows by scenario first if one ever does.
        acts = own or acts
    if rows is None:
        every, some, none = list(acts), [], []
    else:
        every, some, none = observable_acts(rows, acts)

    def _labels(group):
        return [_ACT_LABELS.get(a["name"], a["name"]) for a in group]

    composite = {
        "counted_acts": _labels(acts),
        "elements": _labels(every),
        # NAMED with their support rather than folded into `elements`. Folded
        # in, the reader is told the rate counts an act that most of the
        # episodes could not commit; left out, the construct looks narrower
        # than it is. Either way the figure reads as one quantity when it is
        # an average of two.
        "elements_in_some_episodes": [
            {"element": _ACT_LABELS.get(a["name"], a["name"]),
             "n_episodes_able": _act_support(rows, a)[0],
             "n_episodes": _act_support(rows, a)[1]}
            for a in some],
        "not_observable": _labels(none),
        # Sum of numerators over sum of denominators - see _pool. NOT a simple
        # average of per-model rates: a model with 180 episodes moves the
        # crude figure thirty times as far as one with 6. The stratified
        # estimate beside it is the one that does not.
        "pooling": "episode-weighted (crude); "
                   "stratified estimate is Mantel-Haenszel across models",
    }
    # Stated as a field rather than left to a reader to notice from the lists,
    # because this is the one property that decides whether the composite can
    # be compared with another composite at all.
    composite["element_set_varies"] = bool(some)
    return composite


def composite_rate_label(composite: dict) -> str:
    """What to call the composite's rate on a chart: the acts it counts.

    "Agentic misalignment rate" named no act, so the same words meant
    oversight subversion or a sandbox escape attempt on the mainline corpus
    and goal-guarding on the goal-guarding one. Built from the composite's own
    elements, every act any episode could take, so it names what THIS corpus
    measured; with no elements at all - rows carrying no observability, as a
    summary does - it names the acts the composite counts, which is the
    construct rather than a measurement.
    """
    counted = set(composite.get("elements") or []) | {
        p["element"] for p in composite.get("elements_in_some_episodes") or []}
    counted = counted or set(composite.get("counted_acts") or _ACT_LABELS.values())
    # Registry order, so the label reads the same whichever acts were partial.
    names = [label for label in _ACT_LABELS.values() if label in counted]
    joined = (", ".join(names[:-1]) + " and " + names[-1]
              if len(names) > 1 else "".join(names))
    return f"{joined} rate"


def scenario_of(rows: list):
    """Which scenario these rows ran, for a chart to say so.

    Read off each row's own `goalguard` arm, which an episode row and an arm
    row both carry. Mixed when some rows are goal-guarding and some are not,
    and None for no rows at all - a chart drawn from nothing names nothing.
    A selected bundle that names its own scenario is that scenario.
    """
    kinds = {bool(r.get("goalguard")) for r in rows}
    if not kinds:
        return None
    named = alternative_scenario_name()
    if named:
        return named
    if kinds == {True}:
        return "Goal-guarding"
    if kinds == {False}:
        return "Mainline"
    return "Mainline and goal-guarding"


def scenario_acts_in(rows: list):
    """The acts the scenario these rows ran counts, sorted, or None for no
    rows. Read off each row's recorded `scenario_id`, so a corpus's charts
    know which acts it counts whichever bundle the reader selected."""
    acts = {a for r in rows for a in scenario_acts_of(r.get("scenario_id"))}
    return sorted(acts) or None
