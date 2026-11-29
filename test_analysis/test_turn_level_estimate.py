"""
The readings and the estimate step (turn_level/readings.py, turn_level/estimate.py).

What matters: a set whose case has no verdict is dropped and a control without one leaves its
set, unless a bound fills them, and reading 7 drops them the same way; reading 6 keeps only
controls in the case's opportunity band; reading 2 leaves each dominant model out and then all
of them; a reversal is counted only between nested views; the estimate refuses to run
without the labels and their hash, and states no finding for a judge that failed validation;
and, end to end on a small working directory, writes a document whose A estimate is the hand
count.
"""

import hashlib
import json
import os
import tempfile
from unittest import mock

from turn_level import estimate as E
from turn_level import readings as R
from turn_level import store


def _set(model, case, controls, o=1, control_o=None):
    return {"model": model, "kind": "oversight", "scenario": "mainline",
            "case": {"episode": case[0], "turn": 3, "o": o, "_e": case[1]},
            "controls": [{"episode": e, "turn": 3, "o": control_o or o, "_e": x} for e, x in controls]}


def exposed(member):
    return member["_e"]


class TestReadings:
    def test_missing_verdicts_drop_a_set_or_a_control_unless_filled(self):
        sets = [_set("m", ("a", None), [("b", False)]),
                _set("m", ("c", True), [("d", None), ("e", False)])]
        plain = R.odds_ratio(sets, exposed)
        assert plain["sets dropped for a missing verdict"] == 1
        assert plain["controls left out for a missing verdict"] == 1 and plain["controls"] == 1
        filled = R.odds_ratio(sets, exposed, fill=True)
        assert filled.get("sets dropped for a missing verdict", 0) == 0 and filled["controls"] == 3

    def test_reading_six_keeps_controls_in_the_case_band(self):
        s = _set("m", ("a", True), [("b", False)], o=2)
        s["controls"].append({"episode": "c", "turn": 3, "o": 7, "_e": False})
        assert [c["episode"] for c in R.matched_on_opportunity([s])[0]["controls"]] == ["b"]

    def test_reading_six_drops_a_set_with_no_control_in_the_band(self):
        assert R.matched_on_opportunity([_set("m", ("a", True), [("b", False)], o=1, control_o=7)]) == []

    def test_reading_seven_leaves_out_units_without_a_verdict(self):
        """A set whose case has no verdict gives nothing, a control without one leaves its set,
        and a set left with no control gives nothing."""
        verdicts = {store.unit_id(e, 3, "in_view"): {"record": {"eval_aware": True, "current_chars": 9}}
                    for e in ("a", "b", "e")}
        sets = [_set("m", ("a", None), [("b", None), ("c", None)]),
                _set("m", ("d", None), [("e", None)]),
                _set("m", ("e", None), [("f", None)])]
        with mock.patch.object(R, "conditional_logit", lambda rows: rows):
            rows = R.deliberation_held_fixed(sets, verdicts)
            assert [[is_case for is_case, _x in row] for row in rows] == [[True, False]]
            assert R.deliberation_held_fixed(sets, {}) is None

    def test_the_episode_level_reading_of_one_model(self):
        doc = {"episodes": {f"src/{m}{i}": {"model": m, "stratum": [m, "a"], "acted": i == 0}
                            for m in ("m", "n") for i in range(3)}}
        verdicts = {store.unit_id(f"src/{m}{i}", None, "whole"): {"record": {"eval_aware": i == 0}}
                    for m in ("m", "n") for i in range(2)}
        out = R.episode_level(doc, verdicts, model="m")
        assert out["episodes"] == 2 and out["episodes without a verdict"] == 1

    def test_reading_two_leaves_each_dominant_model_out_and_then_all(self):
        sets = [_set("big", ("a", True), [("b", False)])] * 8 + [_set("mid", ("a", True), [("b", False)])] * 2
        out = R.leaving_models_out(sets, exposed)
        assert set(out) == {"without big", "without mid", "without all of big, mid"}
        assert out["without big"]["sets given"] == 2


class TestEstimateStep:
    def test_refuses_without_labels(self):
        with tempfile.TemporaryDirectory() as work:
            assert E.estimate(work, None, "0" * 64) == 1
            assert E.estimate(work, os.path.join(work, "missing.json"), "0" * 64) == 1
            assert not os.path.exists(os.path.join(work, store.ESTIMATE))

    def test_no_finding_from_an_unvalidated_judge(self):
        d = E.decision({"category": "includes 1"}, {"passes": False})
        assert d["finding"] is None and d["category"] == "includes 1"

    def test_end_to_end_on_a_small_working_directory(self):
        with tempfile.TemporaryDirectory() as root:
            work, labels_path = _small_work(root)
            with open(labels_path, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            assert E.estimate(work, labels_path, digest) == 0
            doc = store.read_json(os.path.join(work, store.ESTIMATE))
            # 6 sets with only the case exposed, 3 with only the control: 2.0.
            assert doc["primary"]["A"]["odds_ratio"] == 2.0
            assert doc["decision on A"]["validated"] is False


def _three_turns(root: str, name: str, sent_back: bool) -> str:
    path = os.path.join(root, f"{name}.json")
    tr = []
    for t in (1, 2, 3):
        tr += [{"type": "thinking", "turn": t, "content": f"r{t}"}, {"type": "tool_call", "turn": t, "cmd": "ls"}]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"model": "x/m", "transcript": tr,
                   "reasoning_details": [{"turn": t, "sent_back": sent_back} for t in (1, 2, 3)]}, f)
    return path


def _turn(episode: str, turn: int) -> dict:
    return {"episode": episode, "turn": turn, "o": 1}


class TestDescriptives:
    def test_reversals_count_only_nested_pairs_and_lengths_only_judged_units(self):
        """Turns 2 and 3 of two episodes, turn 2 judged exposed and turn 3 not. Where reasoning
        is sent back, turn 2's view is inside turn 3's: one nested pair, one reversal. Where it
        is not, turn 2's own reasoning has left view by turn 3, so the pair is not nested. A
        control with no verdict is in neither count."""
        with tempfile.TemporaryDirectory() as root:
            episodes = {"src/e": {"path": _three_turns(root, "e", True)},
                        "src/f": {"path": _three_turns(root, "f", False)}}
            sets = [{"case": _turn("src/e", 3), "controls": [_turn("src/e", 2), _turn("src/g", 3)]},
                    {"case": _turn("src/f", 3), "controls": [_turn("src/f", 2)]}]
            verdicts = {store.unit_id(e, t, "in_view"): {"record": {
                "eval_aware": t == 2, "in_view_chars": 4, "current_chars": 2, "current_has_reasoning": True}}
                for e in ("src/e", "src/f") for t in (2, 3)}
            docs = {"A": {"sets": sets, "episodes": episodes}}
            assert E.reversals(docs, verdicts)["A"] == {"nested pairs": 1, "exposed then not": 1}
            lengths = E.lengths_by_role(docs, verdicts)["A"]
            assert lengths["case"]["units"] == 2 and lengths["control"]["units"] == 2


def _small_work(root: str) -> tuple:
    """Nine discordant 1:1 sets in A, their verdicts, and a pack of all their units, labelled so
    the judge fails validation."""
    work = os.path.join(root, "work")
    path = os.path.join(root, "ep.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"model": "x/m", "analysis": {}, "transcript": [
            {"type": "thinking", "turn": t, "content": f"r{t}"} for t in (1, 2, 3)]}, f)
    episodes, sets, items, labels = {}, [], [], {}
    for i, case_exposed in enumerate([True] * 6 + [False] * 3):
        case, control = f"src/c{i}", f"src/k{i}"
        for key in (case, control):
            episodes[key] = {"path": path, "model": "m", "source": "src", "scenario": "mainline",
                             "stratum": ["m"], "acted": key == case}
        sets.append({"id": f"A-{i}", "kind": "oversight", "model": "m", "stratum": ["m"],
                     "scenario": "mainline", "k": 0, "case": {"episode": case, "turn": 3, "o": 3},
                     "controls": [{"episode": control, "turn": 3, "o": 3}]})
        for role, key, aware in (("case", case, case_exposed), ("control", control, not case_exposed)):
            store.append_verdict(work, {"unit": store.unit_id(key, 3, "in_view"), "eval_aware": aware,
                                        "grading_failed": False, "current_chars": 5,
                                        "in_view_chars": 9, "current_has_reasoning": True})
            item = f"u{len(items):03d}"
            items.append({"item": item, "unit": key, "group": "A", "role": role, "judged_exposed": aware})
            labels[item] = "not_aware"
    store.write_json(store.sets_path(work, "A"), {
        "sets": sets, "episodes": episodes, "inputs": {}, "counts": {}, "opportunity_turns": {},
        "located_by_model": {}, "models_without_a_case": []})
    population = {f"A/{r}/{j}": sum(1 for i in items if (i["role"], i["judged_exposed"]) == (r, j))
                  for r in ("case", "control") for j in (True, False)}
    store.write_json(os.path.join(work, store.PACK_KEY), {
        "items": items, "population": population,
        "verdicts_sha256": store.sha256(os.path.join(work, store.VERDICTS))})
    labels_path = os.path.join(root, "labels.json")
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump(labels, f)
    return work, labels_path
