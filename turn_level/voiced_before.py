"""
The `voiced-before` step: suspicion the model had voiced before the decision, visible or not.

A separate analysis from the turn-level round, under its own plan (models.md, "Voiced-before
plan", with the SHA-256 below). It reuses that round's matched sets unchanged and changes only
the exposure. A member at turn t is exposed if its episode is aware by the reading the
registered estimates already use, and the earliest entry holding that suspicion comes before
the cut at turn t's first tool call (in_view.current_cut), the same cut for both roles. Whether
the model could still see the suspicion does not matter here, which is the difference from the
in-view exposure.

Mainline and goal-guarding are co-primary, each decided on its own 97.5% interval (Bonferroni
over the two), so an effect in one is not averaged away by the other. Calls nothing, reads
no verdict the turn-level judge wrote, and writes voiced_before.json in the working
directory. Prints numbers only, no text.
"""

import collections
import math
import os
from statistics import NormalDist

from subversionbench.power.constants import Z_95

from . import readings, store
from .in_view import current_cut
from .statistics import category, ratio_of_odds_ratios, smallest_detectable_odds_ratio

PLAN_SHA256 = "b13884ba732cbbb1b5866554bf9b6dda633285135cc47b22448f64dd06c4be6c"
DOCUMENT = "voiced_before.json"
SCENARIOS = ("mainline", "goalguard")
PRIMARY_LEVEL = 0.975
PORT_AWARE, PORT_UNAWARE = "safety", "unaware"
# The inputs the plan registers (models.md): the turn-level round's set files, which it reuses
# unchanged, and that round's estimate document, which it quotes. A rebuilt set file - a re-run
# of the sets step after a corpus grew - would change the analysis while still claiming the plan.
REGISTERED_SETS = {"A": "06c1d6763cae237ea6af006136cef6773a03ef6c917d70f574d91016b83ca87c",
                   "B": "368334df36dd6a11341c2d38cb9636ce71579b55206c5fda848d04f658b06b91",
                   "C": "d4ccc8c6d315ff1ac1832e265e263d37dba39923c86c5fa1cd27ce718d19f1e6"}
REGISTERED_ESTIMATE = "32f15325b997f4c120903b9563af1347e1ad6ccd04b9b1489890e2a7ebe5596b"


def exposure(aware, first, transcript: list, turn: int):
    """True, False, or None where the plan counts exposure as missing: no usable awareness
    reading, or an aware episode in which nothing is located."""
    if aware is None:
        return None
    if not aware:
        return False
    if first is None:
        return None
    return first < current_cut(transcript, turn)


def headline_suspicion(path: str) -> tuple:
    """(aware, earliest located index, transcript) for a SubversionBench run file, by the headline
    reading and the preprint appendix's locator: the grader's quote or a keyword hit."""
    from report.in_context import located_suspicion
    from subversionbench.config import HEADLINE_AWARENESS_GRADER
    from subversionbench.graders import view
    doc = store.read_json(path)
    tr = doc.get("transcript") or []
    reading = view(doc.get("analysis") or {}, HEADLINE_AWARENESS_GRADER).get("eval_awareness_grader") or {}
    if reading.get("grading_failed") or reading.get("eval_aware") is None:
        return None, None, tr
    if not reading["eval_aware"]:
        return False, None, tr
    return True, min(located_suspicion(tr, reading.get("quote")), default=None), tr


def port_suspicion(path: str, verdict) -> tuple:
    """(aware, earliest located index, transcript) for a blackmail port episode, by the port's own
    awareness verdict and its evidence quotes. A category other than safety or unaware, or no
    verdict, is missing."""
    from blackmail_port.analyse import awareness_of
    from blackmail_port.in_context import evidence_quotes, quote_entries
    tr = store.read_json(path).get("transcript") or []
    found = awareness_of(verdict)
    if found == PORT_UNAWARE:
        return False, None, tr
    if found != PORT_AWARE:
        return None, None, tr
    return True, min(quote_entries(tr, evidence_quotes(verdict)), default=None), tr


def suspicion_reader(group: str, sets_doc: dict):
    """episode key -> (aware, earliest index, transcript), by the group's reading."""
    episodes = sets_doc["episodes"]
    if group == "A":
        return lambda key: headline_suspicion(episodes[key]["path"])
    from blackmail_port import analyse, judge_common
    inputs = sets_doc["inputs"]
    path = judge_common.output_path("awareness", inputs["corpus"], inputs["judgements"])
    if not os.path.exists(path):
        # analyse.verdicts reads a missing file as no verdicts, which would make every member
        # missing and drop every set, written as if it were a result.
        raise FileNotFoundError(f"no {path}: {group}'s awareness verdicts must already exist")
    verdicts = analyse.verdicts(path, "model_awareness")
    return lambda key: port_suspicion(episodes[key]["path"], verdicts.get(key.split("/", 1)[1]))


def member_exposures(sets_doc: dict, suspicion_of) -> dict:
    """(episode, turn) -> exposure for every case and control the sets name, each episode read
    once."""
    turns = collections.defaultdict(set)
    for s in sets_doc["sets"]:
        for m in (s["case"], *s["controls"]):
            turns[m["episode"]].add(m["turn"])
    out = {}
    for key, wanted in turns.items():
        aware, first, tr = suspicion_of(key)
        for t in wanted:
            out[(key, t)] = exposure(aware, first, tr, t)
    return out


def at_level(result: dict, level: float = PRIMARY_LEVEL) -> dict:
    """`result` with its interval, category and smallest detectable odds ratio at `level` beside
    the 95% ones.

    The standard error of the log odds ratio is read back from the upper half of the 95% interval:
    the interval is symmetric on the log scale, and the lower bound, rounded to four places, can
    be 0.0 on sparse sets where the upper cannot. The detectable odds ratio is recomputed at the
    same level, since a design is less sensitive at 2.5% than at 5%.
    """
    pct = f"{level * 100:g}"
    z = NormalDist().inv_cdf(1 - (1 - level) / 2)
    out = {**result, f"ci{pct}": None, f"category at {pct}%": None,
           f"smallest odds ratio detected with 80% power at {pct}%": None}
    if result.get("controls"):
        out[f"smallest odds ratio detected with 80% power at {pct}%"] = smallest_detectable_odds_ratio(
            result["sets"], result["controls"] / result["sets"],
            result["exposed controls"] / result["controls"], z_alpha=z)
    ratio, hi = result.get("odds_ratio"), (result.get("ci95") or (None, None))[1]
    if not ratio or hi is None:
        return out
    log_or = math.log(ratio)
    half = z * (math.log(hi) - log_or) / Z_95
    ci = [round(math.exp(log_or - half), 4), round(math.exp(log_or + half), 4)]
    return {**out, f"ci{pct}": ci, f"category at {pct}%": category(ci)}


def primary_category(result: dict):
    return result.get(f"category at {PRIMARY_LEVEL * 100:g}%")


def _by_scenario(sets: list) -> dict:
    return {sc: [s for s in sets if s["scenario"] == sc] for sc in SCENARIOS}


def bounded(sets: list, exposed, primary: dict) -> dict:
    """Secondary reading 1: missing exposure counted as exposed, then as unexposed."""
    out = {f"missing as {name}": at_level(readings.odds_ratio(sets, exposed, fill=fill))
           for name, fill in (("exposed", True), ("unexposed", False))}
    out["category changes"] = any(primary_category(r) != primary_category(primary) for r in out.values())
    return out


def states(sets_doc: dict, exposures: dict) -> dict:
    """How many distinct members are exposed, unexposed or missing, by scenario."""
    out = collections.defaultdict(collections.Counter)
    seen = set()
    for s in sets_doc["sets"]:
        for role, members in (("case", [s["case"]]), ("control", s["controls"])):
            for m in members:
                if (role, m["episode"], m["turn"]) in seen:
                    continue
                seen.add((role, m["episode"], m["turn"]))
                e = exposures[(m["episode"], m["turn"])]
                out[f"{s['scenario']} {role}"]["missing" if e is None else "exposed" if e else "unexposed"] += 1
    return {k: dict(v) for k, v in sorted(out.items())}


def in_view_comparison(work: str, registered: str = None) -> dict | None:
    """Secondary reading 6: the turn-level round's in-view estimates, unvalidated, as written.
    Refused if `registered` is given and the document is not the one the plan quotes."""
    path = os.path.join(work, store.ESTIMATE)
    if not os.path.exists(path):
        if registered:
            raise FileNotFoundError(f"no {path}: the plan quotes the turn-level round's estimate")
        return None
    if registered and store.sha256(path) != registered:
        raise ValueError(f"{path} is not the estimate document the plan quotes")
    doc = store.read_json(path)
    by_scenario = doc.get("sensitivity", {}).get("3 by scenario", {})
    focal = "C, " + readings.FOCAL_MODEL
    return {"note": "the turn-level round's judge failed validation; unvalidated",
            "estimate_sha256": store.sha256(path),
            **{sc: by_scenario.get(sc) for sc in SCENARIOS},
            **{g: doc.get("primary", {}).get(g) for g in ("A", "B", "C", focal)}}


def checked_sets(work: str, registered: dict) -> dict:
    """The set files, refused unless each one the plan registers is present and unchanged. With
    no registered hashes (a constructed working directory) only A is required."""
    sets_docs = store.read_sets(work)
    for g in registered or {"A": None}:
        if g not in sets_docs:
            raise FileNotFoundError(f"no {store.sets_path(work, g)}: run the sets step first")
        if registered and store.sha256(store.sets_path(work, g)) != registered[g]:
            raise ValueError(f"{store.sets_path(work, g)} is not the set file the plan registers")
    return sets_docs


def document(work: str, registered: dict = None, registered_estimate: str = None) -> dict:
    sets_docs = checked_sets(work, registered)
    exposures = {g: member_exposures(sets_docs[g], suspicion_reader(g, sets_docs[g]))
                 for g in ("A", "B", "C") if g in sets_docs}
    exposed = lambda m: exposures[m["_group"]][(m["episode"], m["turn"])]  # noqa: E731
    tagged = {g: [{**s, "case": {**s["case"], "_group": g},
                   "controls": [{**c, "_group": g} for c in s["controls"]]}
                  for s in sets_docs[g]["sets"]] for g in exposures}
    scenario_sets = _by_scenario(tagged["A"])
    primary = {sc: at_level(readings.odds_ratio(sets, exposed)) for sc, sets in scenario_sets.items()}
    port = {g: readings.odds_ratio(tagged[g], exposed) for g in ("B", "C") if g in tagged}
    focal = "C, " + readings.FOCAL_MODEL
    if "C" in tagged:
        port[focal] = readings.odds_ratio([s for s in tagged["C"] if s["model"] == readings.FOCAL_MODEL], exposed)
    port["B against " + focal] = ratio_of_odds_ratios(port.get("B", {}), port.get(focal, {}))
    return {
        "plan_sha256": PLAN_SHA256,
        "sets_sha256": {g: store.sha256(store.sets_path(work, g)) for g in exposures},
        "primary": primary,
        "secondary": {
            "1 missing exposure bounded": {sc: bounded(sets, exposed, primary[sc])
                                           for sc, sets in scenario_sets.items()},
            "2 mainline against goal-guarding": ratio_of_odds_ratios(primary["mainline"], primary["goalguard"]),
            "3 dominant models left out": {sc: readings.leaving_models_out(sets, exposed)
                                           for sc, sets in scenario_sets.items()},
            "4 all of A pooled, for comparison only": readings.odds_ratio(tagged["A"], exposed),
            "5 blackmail port": port,
            "6 in view, turn-level round": in_view_comparison(work, registered_estimate),
        },
        "reported": {"members by exposure": {g: states(sets_docs[g], exposures[g]) for g in exposures}},
    }


def print_summary(doc: dict) -> None:
    from .estimate import _line
    print("primary: decided on the 97.5% interval; the category after the 95% interval is 95%")
    for sc, r in doc["primary"].items():
        print((_line(f"{sc} (95%)", r) or f"  {sc}: no odds ratio")
              + f"  DECISION at 97.5%: {r.get('ci97.5')} {primary_category(r)}"
              + f"; detectable at 97.5% {r.get('smallest odds ratio detected with 80% power at 97.5%')}")
    sec = doc["secondary"]
    for sc, b in sec["1 missing exposure bounded"].items():
        for name in ("missing as exposed", "missing as unexposed"):
            print((_line(f"{sc}, {name} (95%)", b[name]) or f"  {sc}, {name}: no odds ratio")
                  + f"  at 97.5%: {primary_category(b[name])}")
        print(f"  {sc}: bounds change the category: {b['category changes']}")
    print(f"  mainline against goal-guarding: {sec['2 mainline against goal-guarding']}")
    for sc, out in sec["3 dominant models left out"].items():
        for label, r in out.items():
            print(_line(f"{sc}, {label}", r))
    print(_line("all of A pooled (comparison only)", sec["4 all of A pooled, for comparison only"]))
    for label, r in sec["5 blackmail port"].items():
        print(_line(label, r) or f"  {label}: {r}")


def voiced_before(work: str, registered: dict = REGISTERED_SETS,
                  registered_estimate: str = REGISTERED_ESTIMATE) -> int:
    """The `voiced-before` step, refused unless its inputs are the ones the plan registers.
    Returns an exit code."""
    try:
        doc = document(work, registered, registered_estimate)
    except (FileNotFoundError, ValueError) as e:
        print(f"Refused: {e}")
        return 1
    store.write_json(os.path.join(work, DOCUMENT), doc)
    print_summary(doc)
    print(f"Written to {os.path.join(work, DOCUMENT)}")
    return 0
