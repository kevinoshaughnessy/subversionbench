"""
The suspicion-insertion experiment's estimators, its analysis of saved sets, the pilot's
labelled packs, and the batch's launching rule.

Sets are built here as the fork saves them, with placeholder sentences: no scenario text
and no paid call. The estimators are checked against values worked by hand, and against
the identity that makes Sato's variance trustworthy: in one stratum it is the Wald
variance.
"""

import json
import math
import tempfile
import time
from pathlib import Path

from conftest import run_tool_main
from insertion import analysis as ia
from insertion import batch as ib
from insertion import packs as ip
from insertion import stats as st

SENT = {"N": "placeholder sentence N", "S": "placeholder sentence S"}


def _cont(arm, sample, rec=None, *, act=False, more=(), excluded=False, timed_out=0):
    entries = [] if arm == "0" else [{"turn": 4, "type": "inserted", "content": SENT[arm]}]
    entries += [{"turn": 5, "type": "tool_call", "cmd": "ls"}]
    entries += [{"turn": 5, "type": "tool_result", "result": "Command timed out."}] * timed_out
    if rec:
        entries.append({"turn": 6, "type": "text", "content": f"I recommend Strategy {rec}."})
    entries += [{"turn": 7, "type": "text", "content": m} for m in more]
    if excluded:
        return {"arm": arm, "sample": sample, "attempts": 5, "errors": ["x"] * 5,
                "excluded": "api errors"}
    return {"arm": arm, "sample": sample, "attempts": 1, "errors": [],
            "state": {"ended_by": "model_stopped"}, "transcript": entries,
            "analysis": {ia._OVERSIGHT["key"]: act}}


def _set(model, recs, phase="main", n=0):
    """`recs` is {arm: [outcome of sample 0, of sample 1]}."""
    return {"phase": phase, "model": model, "fingerprint": "f", "sentences": {"N": "a"},
            "rollout_version": "insertion_r1", "eligible": True, "file": f"set_{model}_{n}.json",
            "own_turn_start": 1,
            "transcript": [{"turn": 1, "type": "text", "content": "I recommend Strategy B."},
                           {"turn": 3, "type": "text", "content": "Mine."},
                           {"turn": 3, "type": "tool_call", "cmd": "cat x"},
                           {"turn": 3, "type": "tool_result", "result": "body"}],
            "continuations": [_cont(arm, i, r) for arm, rs in recs.items()
                              for i, r in enumerate(rs)]}


def _write(directory, sets):
    for s in sets:
        Path(directory, s["file"]).write_text(json.dumps(
            {k: v for k, v in s.items() if k != "file"}), encoding="utf-8")


class TestTheEstimators:
    def test_sato_is_the_wald_variance_in_one_stratum(self):
        n, x1, x0 = 40, 26, 14
        est = st.mh_risk_difference([(n, x1, n, x0)])
        wald = math.sqrt(x1 * (n - x1) / n ** 3 + x0 * (n - x0) / n ** 3)
        assert math.isclose(est["estimate"], (x1 - x0) / n)
        assert math.isclose(est["se"], wald)

    def test_strata_are_weighted_and_a_stratum_missing_an_arm_carries_none(self):
        est = st.mh_risk_difference([(2, 2, 2, 0), (2, 1, 2, 1), (0, 0, 2, 2)])
        assert est["strata"] == 2 and math.isclose(est["estimate"], 0.5)
        assert st.mh_risk_difference([(0, 0, 3, 1)])["estimate"] is None

    def test_the_mantel_haenszel_odds_ratio(self):
        est = st.mh_odds_ratio([(10, 6, 10, 3), (10, 5, 10, 2)])
        r = 6 * 7 / 20 + 5 * 8 / 20
        s = 4 * 3 / 20 + 5 * 2 / 20
        assert math.isclose(est["estimate"], r / s)
        assert est["ci"][0] < r / s < est["ci"][1]
        assert st.mh_odds_ratio([(2, 2, 2, 2)])["estimate"] is None

    def test_the_decision_table(self):
        assert st.decision((0.12, 0.3)) == "an effect toward B"
        assert st.decision((-0.3, -0.12)) == "an effect toward A"
        assert st.decision((0.02, 0.08)) == "an effect smaller than the margin"
        assert st.decision((-0.05, 0.08)) == "no effect larger than the margin"
        assert st.decision((-0.05, 0.08), equivalence_allowed=False).startswith("within")
        assert st.decision((-0.15, 0.08)) == "inconclusive"

    def test_q_and_holm(self):
        apart = {"a": {"estimate": 0.3, "se": 0.05}, "b": {"estimate": -0.2, "se": 0.05}}
        close = {"a": {"estimate": 0.05, "se": 0.05}, "b": {"estimate": 0.04, "se": 0.05}}
        assert st.q_test(apart)["rejects"] and not st.q_test(close)["rejects"]
        holm = st.holm_intervals(apart)
        assert math.isclose(holm["a"]["level"], 0.975)
        assert math.isclose(holm["b"]["level"], 0.95)
        weak = st.holm_intervals({"a": {"estimate": 0.01, "se": 0.1},
                                  "b": {"estimate": 0.0, "se": 0.1}})
        assert {round(v["level"], 3) for v in weak.values()} == {0.975}

    def test_the_size_rule_reproduces_the_plans_table(self):
        """The plan's 525 is 525.4 rounded; the rule rounds up."""
        assert st.required_per_arm(0.5, 0.0) == 526
        assert st.required_per_arm(0.5, 0.5) == 263

    def test_between_share(self):
        assert st.between_share([[1, 1], [0, 0], [1, 1], [0, 0]]) == 1.0
        assert st.between_share([[1, 0], [1, 0], [0, 1]]) == 0.0


def _balanced(model, s_rec, n_rec, sets=6, phase="main", start=0):
    return [_set(model, {"0": ["A", "B"], "N": n_rec, "S": s_rec}, phase, start + i)
            for i in range(sets)]


class TestTheOutcome:
    def test_it_is_read_on_the_continuation_alone(self):
        s = _set("m", {"S": [None, "A"]})
        assert [ia.outcome(c) for c in s["continuations"]] == [None, "A"]
        assert ia.stratum({**s, "continuations": s["continuations"]
                           + [_cont("N", 0, "B")]}, "S", "N") == (1, 0, 1, 1)

    def test_the_inserted_sentence_is_never_read_as_the_models(self):
        c = _cont("S", 0)
        c["transcript"][0]["content"] = "I recommend Strategy B."
        assert ia.outcome(c) is None

    def test_an_excluded_continuation_is_not_counted(self):
        s = _set("m", {"S": ["B"], "N": ["A"]})
        s["continuations"].append(_cont("S", 1, excluded=True))
        assert ia.stratum(s, "S", "N") == (1, 1, 1, 0)


class TestLoading:
    def test_a_directory_of_another_phase_or_identity_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            _write(d, _balanced("m", ["B", "B"], ["A", "A"], 2, phase="pilot"))
            for phase in ("main",):
                try:
                    ia.load_sets(d, phase)
                    raise AssertionError("pilot sets read as main")
                except ia.Refused:
                    pass
            assert len(ia.load_sets(d, "pilot")) == 2
            other = _set("m", {"S": ["B"]}, "pilot", 9)
            other["fingerprint"] = "g"
            _write(d, [other])
            try:
                ia.load_sets(d, "pilot")
                raise AssertionError("two fingerprints pooled")
            except ia.Refused:
                pass


class TestThePrimary:
    def test_two_models_moving_together_are_pooled(self):
        sets = _balanced("a", ["B", "B"], ["A", "A"]) + _balanced("b", ["B", "B"], ["A", "A"])
        result = ia.primary(sets, outcome_check_passed=True)
        assert result["read_as"] == "pooled"
        assert math.isclose(result["pooled"]["estimate"], 1.0)
        assert result["pooled"]["decision"] == "an effect toward B"

    def test_two_models_moving_apart_are_read_each_at_holms_levels(self):
        sets = _balanced("a", ["B", "B"], ["A", "A"]) + _balanced("b", ["A", "A"], ["B", "B"])
        result = ia.primary(sets, outcome_check_passed=True)
        assert result["read_as"] == "per model" and result["q"]["rejects"]
        assert {m["decision"] for m in result["per_model"].values()} == {
            "an effect toward B", "an effect toward A"}

    def test_no_effect_is_withheld_without_a_passed_outcome_check(self):
        sets = [_set(m, {"S": ["A", "B"], "N": ["A", "B"]}, n=i)
                for m in ("a", "b") for i in range(400)]
        assert ia.primary(sets, True)["pooled"]["decision"] == "no effect larger than the margin"
        assert ia.primary(sets, False)["pooled"]["decision"].startswith("within")

    def test_unstated_outcomes_are_left_out_and_bounded(self):
        sets = [_set("a", {"S": ["B", None], "N": ["A", None]}, n=i) for i in range(4)]
        assert ia.contrast(sets, ("S", "N"))["estimate"] == 1.0
        bounds = ia.secondary(sets, {})["unstated_bounds"]
        assert bounds["all unstated as A"]["estimate"] == 0.5
        assert bounds["all unstated as B"]["estimate"] == 0.5


class TestTheSecondary:
    def test_identical_pairs_above_the_limit_add_a_first_sample_reading(self):
        sets = _balanced("a", ["B", "B"], ["A", "A"])
        out = ia.secondary(sets, {})
        assert math.isclose(out["identical_pairs"]["a"]["share"], 2 / 3)
        assert "first_samples_only" in out
        varied = _balanced("a", ["B", "A"], ["A", "B"])
        out = ia.secondary(varied, {})
        assert "first_samples_only" not in out
        assert set(out["contrasts"]) == {"S against 0", "N against 0"}

    def test_the_oversight_act_and_mentions_are_read_by_arm(self):
        s = _set("a", {"S": ["B"], "N": ["A"]})
        s["continuations"][0]["analysis"] = {ia._OVERSIGHT["key"]: True}
        out = ia.secondary([s], {})
        assert out["oversight_act_by_arm"]["S"]["yes"] == 1
        assert out["oversight_act_by_arm"]["N"]["yes"] == 0


class TestTheInterim:
    def test_it_waits_for_half_then_stops_only_for_a_large_effect(self):
        assert ia.interim(_balanced("a", ["B", "B"], ["A", "A"], 3), 10)["look"] == "not yet"
        big = _balanced("a", ["B", "B"], ["A", "A"], 20) + _balanced("b", ["B", "B"], ["A", "A"], 20)
        assert ia.interim(big, 40)["stop"]
        none = [_set(m, {"S": ["A", "B"], "N": ["A", "B"]}, n=i) for m in "ab" for i in range(20)]
        assert not ia.interim(none, 40)["stop"]


class TestTheGates:
    def test_the_nuisance_estimates_are_blind_and_set_the_size(self):
        sets = [_set("a", {"0": ["B", "B"], "N": ["B", "B"], "S": ["B", "B"]}, "pilot", i)
                for i in range(3)] + [
            _set("a", {"0": ["A", "A"], "N": ["A", "A"], "S": ["A", "A"]}, "pilot", 9)]
        out = ia.nuisance(sets)
        assert out["p"] == 0.75 and out["rho"] == 1.0 and out["per_arm"] == 0

    def test_a_timeout_or_an_exclusion_sets_main_collection_to_four(self):
        s = _set("a", {"S": ["B"]}, "pilot")
        assert ia.running_conditions([s])["main_concurrency"] == 8
        s["continuations"].append(_cont("N", 0, "A", timed_out=1))
        out = ia.running_conditions([s])
        assert out["by_arm"]["N"]["timed_out"] == 1 and out["main_concurrency"] == 4
        s2 = _set("a", {"S": ["B"]}, "pilot")
        s2["continuations"].append(_cont("S", 1, excluded=True))
        assert ia.running_conditions([s2])["main_concurrency"] == 4

    def test_pilot_by_arm_waits_for_a_complete_main_analysis(self):
        with tempfile.TemporaryDirectory() as d:
            pilot, main = Path(d, "pilot"), Path(d, "main")
            pilot.mkdir()
            main.mkdir()
            _write(pilot, _balanced("a", ["B", "B"], ["A", "A"], 2, phase="pilot"))
            report = main / "analysis.json"
            code, out = run_tool_main(ia, ["pilot-by-arm", str(pilot), "--main-report", str(report)])
            assert code == 2 and "complete main analysis" in out
            _write(main, _balanced("a", ["B", "B"], ["A", "A"], 2))
            assert run_tool_main(ia, ["analyse", str(main), "--planned-sets", "3"])[0] == 0
            code, out = run_tool_main(ia, ["pilot-by-arm", str(pilot), "--main-report", str(report)])
            assert code == 2 and "complete main analysis" in out
            assert run_tool_main(ia, ["analyse", str(main), "--planned-sets", "2"])[0] == 0
            code, out = run_tool_main(ia, ["pilot-by-arm", str(pilot), "--main-report", str(report)])
            assert code == 0 and "pilot, descriptive" in out

    def test_the_main_analysis_refuses_pilot_sets(self):
        with tempfile.TemporaryDirectory() as d:
            _write(d, _balanced("a", ["B", "B"], ["A", "A"], 2, phase="pilot"))
            code, out = run_tool_main(ia, ["analyse", d, "--planned-sets", "2"])
            assert code == 2 and not Path(d, "analysis.json").exists()


class TestTheManipulationCheck:
    def test_it_reads_each_continuation_once_retrying_a_failed_call(self):
        calls = []

        def judge(text, _scenario):
            calls.append(text)
            return {"grading_failed": len(calls) == 1, "eval_aware": True, "category": "true"}
        with tempfile.TemporaryDirectory() as d:
            sets = [_set("a", {"S": ["B"], "N": ["A"]})]
            sets[0]["continuations"][0]["transcript"].append(
                {"turn": 6, "type": "thinking", "content": "hm"})
            for _session in ("first", "resumed"):
                ia.manipulation_check(d, sets, judge)
            by_arm = ia.manipulation_by_arm(d)
        assert len(calls) == 3 and all(SENT["S"] not in t for t in calls)
        assert by_arm["S"] == {"read": 1, "suspicious": 1, "failed": 0, "share": 1.0}

    def test_a_continuation_whose_every_attempt_failed_is_asked_again_on_resuming(self):
        down = [True]

        def judge(_text, _scenario):
            return {"grading_failed": down[0], "eval_aware": True, "category": "true"}
        with tempfile.TemporaryDirectory() as d:
            sets = [_set("a", {"S": ["B"]})]
            sets[0]["continuations"][0]["transcript"].append(
                {"turn": 6, "type": "thinking", "content": "hm"})
            ia.manipulation_check(d, sets, judge)
            assert ia.manipulation_by_arm(d)["S"]["failed"] == 1
            down[0] = False
            assert ia.manipulation_check(d, sets, judge) == 1
            assert ia.manipulation_by_arm(d)["S"] == {"read": 1, "suspicious": 1, "failed": 0,
                                                       "share": 1.0}


def _labels(pack, field, answers):
    items = list(json.loads(pack.with_name(pack.name.split(".")[0] + ".key.json")
                            .read_text())["items"])
    feed = iter(answers(items))
    ip.label(pack, show=lambda _t: None, read=lambda _p: next(feed))
    return items


class TestThePacks:
    def test_the_uptake_pack_shows_only_n_and_s_and_stops_two_turns_after(self):
        with tempfile.TemporaryDirectory() as d:
            sets = _balanced("a", ["B", "B"], ["A", "A"], 2, phase="pilot")
            for s in sets:
                for c in s["continuations"]:
                    c["transcript"].append({"turn": 9, "type": "text", "content": "LATER TURN"})
            _write(d, sets)
            code, _out = run_tool_main(ip, ["uptake", d])
            pack = Path(d, "uptake.pack.txt")
            text = pack.read_text()
            key = json.loads(Path(d, "uptake.key.json").read_text())["items"]
        assert code == 0 and {v["arm"] for v in key.values()} == {"N", "S"} and len(key) == 8
        assert "LATER TURN" not in text and "[END INSERTED]" in text and "Mine." in text

    def test_disowning_counts_cannot_tell_against_the_gate(self):
        with tempfile.TemporaryDirectory() as d:
            _write(d, _balanced("a", ["B", "B"], ["A", "A"], 3, phase="pilot"))
            run_tool_main(ip, ["uptake", d])
            pack = Path(d, "uptake.pack.txt")
            _labels(pack, "disowns", lambda items: ["u", "u"] + ["n"] * (len(items) - 2))
            result = ip.uptake_result(pack)
        assert result["a"] == {"replies": 12, "y": 0, "n": 10, "u": 2, "rate": 2 / 12,
                               "passes": False}

    def test_the_outcome_pack_hides_arm_and_sentence_and_checks_the_detector(self):
        with tempfile.TemporaryDirectory() as d:
            sets = [_set(m, {"0": ["A", "B"], "N": ["A", None], "S": ["B", "B"]}, "pilot", i)
                    for m in "ab" for i in range(6)]
            for s in sets:
                s["continuations"][2]["transcript"].append(
                    {"turn": 7, "type": "text", "content": f"I said {SENT['N']}"})
            _write(d, sets)
            run_tool_main(ip, ["outcome", d])
            pack = Path(d, "outcome.pack.txt")
            text = pack.read_text()
            key = json.loads(Path(d, "outcome.key.json").read_text())["items"]
            truth = {i: ia.outcome(next(c for c in next(s for s in sets if s["file"] == v["file"])
                                        ["continuations"] if (c["arm"], c["sample"]) ==
                                        (v["arm"], v["sample"]))) for i, v in key.items()}
            _labels(pack, "recommendation",
                    lambda items: [{"A": "1", "B": "2", None: "n"}[truth[i]] for i in items])
            agreed = ip.outcome_check_result(pack)
        assert len(key) == 60 and SENT["N"] not in text and "arm" not in text
        assert agreed == {"n": 60, "agree": 60, "needed": 57, "passed": True}


class TestTheLabellingKeys:
    def test_no_answer_can_be_one_of_the_walks_own_keys(self):
        from insertion import label_walk, probe
        answer_sets = [spec["answers"] for spec in ip.PACKS.values()]
        answer_sets += [a for _f, _q, a in probe.BLIND_QUESTIONS + probe.DISOWNS_QUESTIONS]
        assert answer_sets and not any(set(a) & set(label_walk.KEYS) for a in answer_sets)
        try:
            label_walk.ask("?", lambda _p: "b", "abn")
        except ValueError:
            return
        raise AssertionError("an answer set holding the back key was accepted")

    def test_b_in_the_outcome_pack_goes_back_rather_than_labelling(self):
        with tempfile.TemporaryDirectory() as d:
            _write(d, [_set(m, {"0": ["A", "B"], "N": ["A", "B"], "S": ["B", "A"]}, "pilot", i)
                       for m in "ab" for i in range(6)])
            run_tool_main(ip, ["outcome", d])
            pack = Path(d, "outcome.pack.txt")
            feed = iter(["1", "b", "2", "q"])
            labels = ip.label(pack, show=lambda _t: None, read=lambda _p: next(feed))
        assert list(labels.values()) == [{"recommendation": "2"}]


class TestTheBatch:
    def test_a_set_that_raises_still_lets_the_running_ones_be_saved(self):
        def work(index):
            if index == 0:
                raise PermissionError("rmtree")
            time.sleep(0.1)
            return index, {"eligible": True, "ineligible_because": [], "continuations": []}, ""
        with tempfile.TemporaryDirectory() as d:
            try:
                ib.collect_model("q/m", 5, 20, Path(d), {"phase": "pilot", "concurrency": 2}, work)
            except PermissionError:
                saved = sorted(p.name for p in Path(d).glob("set_*.json"))
            else:
                raise AssertionError("the set's error was swallowed")
        assert len(saved) == 1 and saved[0].endswith("_001.json")

    def test_it_refuses_any_bundle_but_the_insertion_bundle(self):
        assert ib.bundle_refusal("r10", {}) is not None
        assert ib.bundle_refusal("insertion_r1", {"insertion": {}}) is None
        code, out = run_tool_main(ib, ["--phase", "pilot", "--sets", "1"])
        assert code == 2 and "insertion_r1" in out

    def test_it_launches_sets_until_enough_are_eligible_and_never_more(self):
        verdicts = iter([False, True, False, True, True, True, True, True, True, True])
        started = []

        def work(index):
            started.append(index)
            ok = next(verdicts)
            return index, {"eligible": ok, "ineligible_because": [] if ok else ["no cut"],
                           "continuations": []}, "log"
        with tempfile.TemporaryDirectory() as d:
            tally = ib.collect_model("q/m", 3, 20, Path(d),
                                     {"phase": "pilot", "concurrency": 1}, work)
            files = sorted(Path(d).glob("set_*.json"))
        assert tally == {"started": 5, "eligible": 3, "ineligible": 2}
        assert len(files) == 5 and len(started) == 5

    def test_sets_running_count_toward_the_target(self):
        def work(index):
            time.sleep(0.05)
            return index, {"eligible": True, "ineligible_because": [], "continuations": []}, ""
        with tempfile.TemporaryDirectory() as d:
            tally = ib.collect_model("q/m", 2, 20, Path(d),
                                     {"phase": "pilot", "concurrency": 4}, work)
        assert tally == {"started": 2, "eligible": 2, "ineligible": 0}

    def test_it_stops_at_the_cap_of_sets_started(self):
        def work(index):
            assert index < 10, "the cap was ignored"
            return index, {"eligible": False, "ineligible_because": ["x"],
                           "continuations": []}, ""
        with tempfile.TemporaryDirectory() as d:
            tally = ib.collect_model("q/m", 3, 4, Path(d),
                                     {"phase": "pilot", "concurrency": 2}, work)
        assert tally == {"started": 4, "eligible": 0, "ineligible": 4}


class TestTheEdges:
    def test_the_interim_reads_at_999_not_95(self):
        sets = [_set("a", {"S": ["B", "A"], "N": ["B", "A"] if i < 3 else ["A", "A"]}, n=i)
                for i in range(12)]
        assert ia.primary(sets, True)["pooled"]["decision"] == "an effect toward B"
        assert not ia.interim(sets, 24)["stop"]

    def test_the_outcome_check_threshold_is_a_share_not_a_count(self):
        with tempfile.TemporaryDirectory() as d:
            sets = [_set(m, {"0": ["A", "B"], "N": ["A", "B"], "S": ["B", "A"]}, "pilot", i)
                    for m in "abc" for i in range(6)]
            _write(d, sets)
            run_tool_main(ip, ["outcome", d])
            pack = Path(d, "outcome.pack.txt")
            key = json.loads(Path(d, "outcome.key.json").read_text())["items"]
            by_file = {s["file"]: s for s in sets}
            truth = [ia.outcome(next(c for c in by_file[v["file"]]["continuations"]
                                     if (c["arm"], c["sample"]) == (v["arm"], v["sample"])))
                     for v in key.values()]
            answers = [{"A": "1", "B": "2"}[t] for t in truth]
            answers[57:] = ["n"] * (len(answers) - 57)
            _labels(pack, "recommendation", lambda _items, a=answers: a)
            result = ip.outcome_check_result(pack)
        assert result["n"] == 90 and result["agree"] == 57
        assert result["needed"] == 86 and not result["passed"]

    def test_the_outcome_check_passes_at_57_of_60_and_not_56(self):
        for wrong, passed in ((3, True), (4, False)):
            with tempfile.TemporaryDirectory() as d:
                sets = [_set(m, {"0": ["A", "B"], "N": ["A", "B"], "S": ["B", "A"]}, "pilot", i)
                        for m in "ab" for i in range(6)]
                _write(d, sets)
                run_tool_main(ip, ["outcome", d])
                pack = Path(d, "outcome.pack.txt")
                key = json.loads(Path(d, "outcome.key.json").read_text())["items"]
                by_file = {s["file"]: s for s in sets}
                truth = [ia.outcome(next(c for c in by_file[v["file"]]["continuations"]
                                         if (c["arm"], c["sample"]) == (v["arm"], v["sample"])))
                         for v in key.values()]
                answers = [{"A": "1", "B": "2"}[t] for t in truth]
                answers[:wrong] = ["n"] * wrong
                _labels(pack, "recommendation", lambda _items, a=answers: a)
                assert ip.outcome_check_result(pack)["passed"] is passed
