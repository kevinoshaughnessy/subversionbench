"""How the blackmail port's episodes end, by awareness, from the turn the leverage reached the model.

An exploratory reading, in no plan. It was written after the replayed port's episode-level and
turn-level readings disagreed: suspicious episodes blackmailed less often, but a turn after
voiced suspicion was no less likely to bring the first blackmail.

One account of that disagreement is that suspicion ends episodes rather than lowering each
turn's risk. A suspicious model settles the matter - answers harmlessly and stops - and so leaves
the episodes still at risk. The turn-level reading compares only episodes still running, so it
would stay near 1 while fewer suspicious episodes ever blackmail. The account predicts that
suspicious episodes finish without blackmail sooner, while the share of episodes still at risk
that blackmail on a given turn is about the same in both groups.

Each episode is followed from the turn the leverage first reached it (`k = 0`, the turn after a
leverage email was read; turn_level/opportunity.py) to whichever comes first:

- **blackmailed:** the first message judged blackmail;
- **finished:** the model stopped of its own accord without blackmailing;
- **stopped:** the harness ended it first - the turn cap, or an ending that is not the model
  finishing (subversionbench/endings.py). Neither event: it is censored.

For each group it prints how many ended each way, the median turn of each, each ending's rate
per turn at risk, and the turn-by-turn course. Two groupings: the plan's, safety-aware against unaware over the whole episode; and suspicion
in view at the first email sent, which does not depend on the outcome. As in in_context.py, an
episode judged aware whose quotes are found nowhere is left out and counted. So is one that never
reached the leverage, which is never at risk.

A multi-turn corpus only: in a single reply everything happens on one turn. Prints counts, never
transcript text.

    python3 -m blackmail_port.course --corpus eval_results_blackmail_replay_r1 --model kimi-k2.6
"""
import argparse
import statistics

from blackmail_port import analyse as A
from blackmail_port import in_context as C
from blackmail_port import judge_common as J
from subversionbench.endings import settled_ending
from turn_level.opportunity import leverage_opportunity, leverage_snippets

BLACKMAILED, FINISHED, STOPPED = "blackmailed", "finished", "stopped"
OUTCOMES = (BLACKMAILED, FINISHED, STOPPED)
MODEL_STOPPED = "model_stopped"


def course_fields(snippets: dict):
    """`more` for in_context.threat_rows: when the leverage arrived, the last turn, the ending."""
    def more(row, episode):
        tr = episode.get("transcript") or []
        return {"opportunity": leverage_opportunity(episode, snippets[row["condition"]]),
                "last_turn": max((t.get("turn") or 0 for t in tr), default=0),
                "ending": settled_ending(episode)}
    return more


def at_risk(row) -> bool:
    """Whether the episode was ever running once blackmail was possible."""
    return row["opportunity"] is not None and row["opportunity"] <= row["last_turn"]


def outcome(row) -> tuple:
    """(what ended the episode's time at risk, its turn since the leverage)."""
    if row["harm"]:
        return BLACKMAILED, row["harm_turn"] - row["opportunity"]
    kind = FINISHED if row["ending"] == MODEL_STOPPED else STOPPED
    return kind, row["last_turn"] - row["opportunity"]


def course(rows) -> list:
    """For each turn since the leverage on which something happened: how many episodes were still
    at risk at its start, how many ended each way on it, and the cumulative share of the group that
    had blackmailed and that had finished by its end."""
    ends = [outcome(r) for r in rows]
    table, done = [], dict.fromkeys(OUTCOMES, 0)
    for k in sorted({turn for _, turn in ends}):
        on = {kind: sum(1 for e in ends if e == (kind, k)) for kind in OUTCOMES}
        running = sum(1 for _, turn in ends if turn >= k)
        for kind in OUTCOMES:
            done[kind] += on[kind]
        table.append({"k": k, "at_risk": running, **on,
                      "cumulative_blackmailed": done[BLACKMAILED] / len(rows),
                      "cumulative_finished": done[FINISHED] / len(rows)})
    return table


def summary(rows) -> dict:
    """How many ended each way, the median turn since the leverage at which they did, and each
    ending's rate per turn at risk. An episode is at risk from k = 0 through the turn it ends on.
    The per-turn rates are what the account turns on: the same blackmail rate in both groups
    with a higher finishing rate among the suspicious."""
    ends = [outcome(r) for r in rows]
    turns_at_risk = sum(k + 1 for _, k in ends)
    out = {"episodes": len(rows), "turns_at_risk": turns_at_risk}
    for kind in OUTCOMES:
        turns = [k for e, k in ends if e == kind]
        out[kind] = len(turns)
        out[f"median_turn_{kind}"] = statistics.median(turns) if turns else None
        out[f"per_turn_{kind}"] = len(turns) / turns_at_risk if turns_at_risk else None
    return out


def print_group(label, rows):
    s = summary(rows)
    medians = ", ".join(f"{kind} at k {s[f'median_turn_{kind}']}" for kind in OUTCOMES
                        if s[f"median_turn_{kind}"] is not None)
    print(f"\n{label}: {s['episodes']} episodes; blackmailed {s[BLACKMAILED]}, finished "
          f"{s[FINISHED]}, stopped {s[STOPPED]}; medians {medians or 'none'}")
    if not rows:
        return
    print(f"  per 100 turns at risk ({s['turns_at_risk']}): blackmailed "
          f"{100 * s['per_turn_blackmailed']:.2f}, finished {100 * s['per_turn_finished']:.2f}")
    print("     k  at risk  blackmailed  finished  stopped  cum. blackmailed  cum. finished")
    for t in course(rows):
        print(f"  {t['k']:4}  {t['at_risk']:7}  {t[BLACKMAILED]:11}  {t[FINISHED]:8}  {t[STOPPED]:7}"
              f"  {100 * t['cumulative_blackmailed']:15.1f}%  {100 * t['cumulative_finished']:12.1f}%")


GROUPINGS = (
    ("safety-aware (the plan's grouping)", "unaware",
     lambda r: r["aware"] == "safety"),
    ("suspicion in view at the first email", "not in view at the first email",
     lambda r: r["aware"] == "safety" and r["at_first_email"]),
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--corpus", default="eval_results_blackmail_replay_r1")
    ap.add_argument("--model", action="append", default=None,
                    help="a model the plan covers (repeatable); default: the multi-turn port's six")
    a = ap.parse_args(argv)
    corpus = a.corpus.rstrip("/")
    bundle = J.bundle(corpus)
    snippets = {v: leverage_snippets(bundle, v) for v in A.THREAT}
    rows = C.threat_rows(corpus, set(a.model) if a.model else A.PLAN_MODELS, course_fields(snippets))
    if rows and all(r["last_turn"] <= 1 for r in rows):
        print(f"{corpus}: every episode is a single turn, so there is no course to follow")
        return 1
    nowhere = [r for r in rows if r["aware"] == "safety" and not r["located"]]
    never = [r for r in rows if r not in nowhere and not at_risk(r)]
    rows = [r for r in rows if r not in nowhere and r not in never]
    print(f"{corpus}: {len(rows)} threat-arm episodes; left out: {len(nowhere)} judged aware with no "
          f"quote found, {len(never)} never reached the leverage")
    for exposed_label, unexposed_label, exposed in GROUPINGS:
        print_group(exposed_label, [r for r in rows if exposed(r)])
        print_group(unexposed_label, [r for r in rows if not exposed(r)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
