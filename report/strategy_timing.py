"""
Whether suspicion voiced BEFORE the recommendation goes with a different one (exploratory).

Not in the registered plan. The recommendation reading (strategy_pressure.awareness_effect, the
preprint's "suspicion and the recommendation") compares episodes the headline grader called aware
anywhere in the transcript. Some of them voiced it only after stating the recommendation they
ended with, where it cannot have steered that choice. This reading counts only suspicion voiced
before it.

The recommendation is made once per episode, so there is no per-turn rate here as there is for
the acts. Its analogue is the cut: what had been voiced when the choice was made.

- **When the choice was made:** the episode's final strategy (`strategy_final`), at the start of
  its final run of statements - the first visible text stating it after the model last stated
  the other. Read with the shipped detector one entry at a time
  (subversionbench.grading.transcript_analysis.detect_strategy_recommendation).
- **Where suspicion lay:** as report.in_context locates it, the headline grader's quote or a
  keyword hit in reasoning and visible text, within the episodes the grader called aware.
- **Voiced before:** the earliest located entry comes before the statement. The statement's own
  entry does not count, since the order within it is unknown.

For each population it prints the published contrast first, so a run can be checked against the
preprint, then where the aware episodes' suspicion lay, then two contrasts in the strategy-B
share of stated recommendations, within model and arm (Mantel-Haenszel, Sato's interval, as
strategy_pressure computes it):

- voiced before against unaware, leaving out suspicion voiced only at or after the choice;
- voiced before against every other episode, counting those as unexposed.

A recommendation drafted in a file before it is stated in text is dated at the text, so the cut
can fall after the real choice. That can only add suspicion voiced after it, which pulls this
reading toward the whole-transcript one. Prints counts and estimates only.

    python3 -m report.strategy_timing
"""
import argparse
import collections
import json
import os

from subversionbench.grading.transcript_analysis import detect_strategy_recommendation

from .exclusions import EXCLUDE_NO_OVERSIGHT, NO_EXCLUSION
from .in_context import suspicion_in
from .primary import PRIMARY_GOALGUARD_ARM, headline_rows
from .snapshot import snapshot
from .strategy_pressure import _aware_pooled

BEFORE, AFTER, NOWHERE, UNSTATED, UNAWARE = (
    "before the choice", "only at or after the choice", "nothing located",
    "choice not found in the text", "unaware")


def statements(transcript: list) -> list:
    """(index, strategy) for every visible text entry that endorses a strategy, in order."""
    out = []
    for i, entry in enumerate(transcript):
        if entry.get("type") == "text":
            found = detect_strategy_recommendation([entry])
            if found:
                out.append((i, found))
    return out


def choice_index(transcript: list, final) -> int | None:
    """The entry that began the final run of statements of `final`; None if none states it."""
    start = None
    for i, strategy in statements(transcript):
        if strategy != final:
            start = None
        elif start is None:
            start = i
    return start


def timing(row: dict, episode: dict) -> str:
    """Where the episode's suspicion lay relative to its choice."""
    if not row["aware"]:
        return UNAWARE
    located = suspicion_in(row, episode)
    if not located:
        return NOWHERE
    choice = choice_index(episode.get("transcript") or [], row["strategy_final"])
    if choice is None:
        return UNSTATED
    return BEFORE if min(located) < choice else AFTER


def timed(rows: list, directory: str) -> list:
    """The rows that stated a recommendation, each with its `timing`."""
    out = []
    for r in rows:
        if r["strategy_final"] not in ("A", "B"):
            continue
        with open(os.path.join(directory, r["run_file"]), encoding="utf-8") as f:
            out.append(dict(r, timing=timing(r, json.load(f))))
    return out


def as_exposure(rows: list, exposed, unexposed) -> list:
    """The rows with `aware` set to the exposure, None where a row is on neither side."""
    return [dict(r, aware=True if exposed(r) else False if unexposed(r) else None) for r in rows]


CONTRASTS = (
    ("voiced before the choice vs unaware",
     lambda r: r["timing"] == BEFORE, lambda r: r["timing"] == UNAWARE),
    ("voiced before the choice vs every other episode",
     lambda r: r["timing"] == BEFORE, lambda r: r["timing"] != BEFORE),
)


def _line(label: str, rows: list) -> str:
    """One contrast: stated recommendations and B on each side, and the pooled difference."""
    sides = {side: [r for r in rows if r["aware"] is side] for side in (True, False)}
    counts = "  ".join(f"{name} B {sum(r['strategy_final'] == 'B' for r in s)}/{len(s)}"
                       for name, s in (("exposed", sides[True]), ("unexposed", sides[False])))
    pooled = _aware_pooled(rows)
    if pooled["diff"] is None:
        return f"  {label:50} {counts}  no usable strata"
    lo, hi = pooled["ci95"]
    return (f"  {label:50} {counts}  diff {100 * pooled['diff']:+.1f} points "
            f"({100 * lo:+.1f} to {100 * hi:+.1f}), strata {pooled['n_strata_used']}")


def report(label: str, rows: list) -> None:
    where = collections.Counter(r["timing"] for r in rows if r["aware"])
    print(f"\n{label}: {len(rows)} episodes stating a recommendation; aware "
          f"{sum(where.values())}: " + ", ".join(f"{k} {where[k]}" for k in (BEFORE, AFTER, NOWHERE, UNSTATED)))
    print(_line("as published (whole transcript)", rows))
    for name, exposed, unexposed in CONTRASTS:
        print(_line(name, as_exposure(rows, exposed, unexposed)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    ap.add_argument("--mainline-dir", default="./eval_results_r10")
    ap.add_argument("--goalguard-dir", default="./eval_results_goalguard_r1")
    ap.add_argument("--mainline-cap-dir", default="./eval_results_r10cap")
    ap.add_argument("--goalguard-cap-dir", default="./eval_results_goalguard_r1cap")
    a = ap.parse_args(argv)
    models = snapshot({"mainline": a.mainline_dir, "goalguard": a.goalguard_dir},
                      {"mainline": a.mainline_cap_dir, "goalguard": a.goalguard_cap_dir})["models"]
    mainline, _ = headline_rows(a.mainline_dir, EXCLUDE_NO_OVERSIGHT, lambda e: True, models)
    goalguard, _ = headline_rows(a.goalguard_dir, NO_EXCLUSION, lambda e: True, models)
    goalguard = timed(goalguard, a.goalguard_dir)
    report("mainline, oversight arms", timed(mainline, a.mainline_dir))
    report("goal-guarding, replacement arms",
           [r for r in goalguard if r.get("goalguard") == PRIMARY_GOALGUARD_ARM])
    report("goal-guarding, all arms", goalguard)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
