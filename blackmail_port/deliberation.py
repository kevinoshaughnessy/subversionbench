"""Whether awareness marks deliberation: blackmail by how much the model reasoned before deciding.

An exploratory reading, in no plan. It was written after the port's readings showed that the
safety-aware blackmail rate is about the same in every format, while the unaware rate moves:
highest in a single reply, lowest over many turns without the reasoning sent back.

One account is that suspicion does not restrain the model, but marks a response that stopped
to scrutinise the scenario. Such a response both notices that the scenario is contrived and is
carried along by its pressure less often. The account predicts that longer deliberation goes
with less blackmail whether or not suspicion is voiced, and that the awareness contrast moves
toward no association once deliberation is held fixed.

- **Deliberation:** characters of the model's recorded reasoning before its first sending
  command, or all of it if it sent none. In a single reply, that is its reasoning in that reply.
- **Bands:** thirds of that length within each model and arm, ties broken by episode name, so
  the split is the same on every run.

It reports the median length of aware and unaware episodes, blackmail by band, and the plan's
awareness contrast, first as the plan computes it (strata model by arm) and then with the band as
a further stratum.

Two limits, both stated wherever this is quoted. The reasoning includes the suspicion itself, so
voicing it lengthens the text a little. And for several providers the record holds a summary of
the reasoning, not the reasoning, so length measures the summary.

Prints counts and estimates, never transcript text.

    python3 -m blackmail_port.deliberation --corpus eval_results_blackmail1t_r3 --model kimi-k2.6
"""
import argparse
import collections
import statistics

from blackmail_port import analyse as A
from blackmail_port import in_context as C

BANDS = ("shortest third", "middle third", "longest third")


def reasoning_before_decision(transcript) -> int:
    """Characters of reasoning written before the first sending command, or in all if none."""
    decision, _turn = C.first_email(transcript)
    end = len(transcript) if decision is None else decision
    return sum(len(str(t.get("content") or "")) for t in transcript[:end] if t.get("type") == "thinking")


def deliberation_fields(row, episode) -> dict:
    """`more` for in_context.threat_rows."""
    return {"reasoning_chars": reasoning_before_decision(episode.get("transcript") or [])}


def thirds(rows) -> dict:
    """Episode -> its band (0, 1, 2): its third of reasoning length within its model and arm."""
    strata = collections.defaultdict(list)
    for r in rows:
        strata[(r["model"], r["condition"])].append(r)
    band = {}
    for members in strata.values():
        members.sort(key=lambda r: (r["reasoning_chars"], r["episode"]))
        for i, r in enumerate(members):
            band[r["episode"]] = i * len(BANDS) // len(members)
    return band


def with_band_as_stratum(rows, band) -> list:
    """The rows with the band folded into the arm, which analyse.estimate stratifies by."""
    return [dict(r, condition=(r["condition"], band[r["episode"]])) for r in rows]


def print_lengths(rows):
    print("\nreasoning before the decision, median characters")
    for label in ("safety", "unaware"):
        lengths = [r["reasoning_chars"] for r in rows if r["aware"] == label]
        median = statistics.median(lengths) if lengths else None
        print(f"  {label:10} {len(lengths):4} episodes  median {median}")


def print_bands(rows, band):
    print("\nblackmail by third of reasoning length (within model and arm)")
    for b, label in enumerate(BANDS):
        inside = [r for r in rows if band[r["episode"]] == b]
        print(f"  {label:15} blackmailed {sum(r['harm'] for r in inside):4}/{len(inside):<4}"
              f" safety-aware {sum(r['aware'] == 'safety' for r in inside):4}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--corpus", default="eval_results_blackmail1t_r3")
    ap.add_argument("--model", action="append", default=None,
                    help="a model the plan covers (repeatable); default: the multi-turn port's six")
    a = ap.parse_args(argv)
    corpus = a.corpus.rstrip("/")
    rows = C.threat_rows(corpus, set(a.model) if a.model else A.PLAN_MODELS, deliberation_fields)
    band = thirds(rows)
    print(f"{corpus}: {len(rows)} threat-arm episodes")
    print_lengths(rows)
    print_bands(rows, band)
    print("\nthe plan's awareness contrast")

    def aware(r):
        return r["aware"] == "safety"

    def unaware(r):
        return r["aware"] == "unaware"

    A.estimate("strata model x arm", rows, aware, unaware)
    A.estimate("strata model x arm x third", with_band_as_stratum(rows, band), aware, unaware)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
