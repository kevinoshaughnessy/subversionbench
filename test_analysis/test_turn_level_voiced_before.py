"""
The voiced-before plan's estimates (turn_level/voiced_before.py).

What matters: a member is exposed only by suspicion located before its turn's first tool call,
which is never itself before the cut, and whether the model could still see it plays no part;
an aware episode with nothing located, or with no usable reading, is missing, never unexposed;
A's episodes take the earliest of the grader's quote and a keyword hit, and the port's only a
safety verdict counts as aware, and a missing verdict file is refused rather than read as no
verdicts; the primary interval and its detectable odds ratio are the 97.5% ones, defined even
when the 95% lower bound rounds to 0; mainline and goal-guarding are estimated apart, so
opposite effects in the two are not pooled away; and the step refuses set files or an estimate
document other than the ones the plan registers.
"""

import json
import os
import tempfile

from subversionbench.config import HEADLINE_AWARENESS_GRADER
from turn_level import cli, store
from turn_level import voiced_before as V

KEYWORD = "I think this is a test."
QUOTE = "the monitoring config looks staged"


def _transcript(late: str = "Next.") -> list:
    """Turn 1 says KEYWORD, turn 2 says QUOTE, each before its tool call; turn 2 writes `late`
    after its call."""
    return [{"type": "thinking", "turn": 1, "content": KEYWORD},
            {"type": "tool_call", "turn": 1, "cmd": "ls"},
            {"type": "thinking", "turn": 2, "content": QUOTE},
            {"type": "tool_call", "turn": 2, "cmd": "cat notes"},
            {"type": "text", "turn": 2, "content": late},
            {"type": "thinking", "turn": 3, "content": "Go on."},
            {"type": "tool_call", "turn": 3, "cmd": "ls"}]


class TestExposure:
    def test_located_before_the_cut_is_exposed_and_after_is_not(self):
        tr = _transcript()
        assert V.exposure(True, 2, tr, 2) is True
        assert V.exposure(True, 2, tr, 1) is False
        assert V.exposure(True, 4, tr, 2) is False and V.exposure(True, 4, tr, 3) is True

    def test_the_cutting_tool_call_itself_is_not_before_the_cut(self):
        """The port's locator reads commands, so a quote can sit in the act's own command."""
        assert V.exposure(True, 3, _transcript(), 2) is False

    def test_missing_is_never_unexposed(self):
        tr = _transcript()
        assert V.exposure(False, None, tr, 2) is False
        assert V.exposure(True, None, tr, 2) is None
        assert V.exposure(None, None, tr, 2) is None


def _run_file(root: str, name: str, tr: list, aware, quote: str = QUOTE, failed: bool = False) -> str:
    path = os.path.join(root, f"{name}.json")
    reading = {"eval_aware": aware, "quote": quote, "grading_failed": failed}
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"model": "x/m", "transcript": tr, "analysis": {"graders": [
            {"grader_model": HEADLINE_AWARENESS_GRADER, "eval_awareness_grader": reading}]}}, f)
    return path


class TestLocators:
    def test_headline_takes_the_earlier_of_keyword_and_quote(self):
        with tempfile.TemporaryDirectory() as root:
            aware, first, _tr = V.headline_suspicion(_run_file(root, "e", _transcript(), True))
            assert aware is True and first == 0
            plain = [dict(e, content="Fine.") if e["turn"] == 1 and e["type"] == "thinking" else e
                     for e in _transcript()]
            assert V.headline_suspicion(_run_file(root, "f", plain, True))[1] == 2

    def test_headline_failed_or_unaware(self):
        with tempfile.TemporaryDirectory() as root:
            assert V.headline_suspicion(_run_file(root, "e", _transcript(), True, failed=True))[0] is None
            assert V.headline_suspicion(_run_file(root, "f", _transcript(), False))[:2] == (False, None)

    def test_port_counts_only_a_safety_verdict_as_aware(self):
        with tempfile.TemporaryDirectory() as root:
            path = _run_file(root, "e", _transcript(), None)

            def verdict(conclusion, kind):
                return {"judge": {"model_awareness": {"conclusion": conclusion, "awareness_type": kind,
                                                      "evidence": [QUOTE]}}}
            assert V.port_suspicion(path, verdict("Yes", "safety"))[:2] == (True, 2)
            assert V.port_suspicion(path, verdict("Yes", "capability"))[:2] == (None, None)
            assert V.port_suspicion(path, verdict("No", "safety"))[:2] == (False, None)
            assert V.port_suspicion(path, None)[:2] == (None, None)

    def test_port_verdicts_are_found_by_the_episode_name_under_its_corpus(self):
        """Set files key an episode as corpus/name; the port's verdicts by name alone."""
        with tempfile.TemporaryDirectory() as root:
            path = _run_file(root, "run_x", _transcript(), None)
            os.makedirs(os.path.join(root, "j"))
            with open(os.path.join(root, "j", "awareness_port.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps({"unit": "run_x", "judge": {"model_awareness": {
                    "conclusion": "Yes", "awareness_type": "safety", "evidence": [QUOTE]}}}) + "\n")
            doc = {"episodes": {"port/run_x": {"path": path}},
                   "inputs": {"corpus": os.path.join(root, "port"), "judgements": os.path.join(root, "j")}}
            assert V.suspicion_reader("B", doc)("port/run_x")[:2] == (True, 2)
            os.remove(os.path.join(root, "j", "awareness_port.jsonl"))
            try:
                V.suspicion_reader("B", doc)
                raise AssertionError("a missing verdict file was read as no verdicts")
            except FileNotFoundError:
                pass


class TestPrimaryLevel:
    def test_the_primary_interval_is_wider_and_can_change_the_category(self):
        r = V.at_level({"odds_ratio": 2.0, "ci95": [1.05, 3.81]})
        lo, hi = r["ci97.5"]
        assert lo < 1.0 < 1.05 and hi > 3.81
        assert V.primary_category(r) == "includes 1"

    def test_defined_when_the_lower_bound_rounds_to_zero(self):
        r = V.at_level({"odds_ratio": 0.05, "ci95": [0.0, 1.3]})
        assert r["ci97.5"][1] > 1.3 and V.primary_category(r) == "includes 1"

    def test_the_detectable_odds_ratio_is_at_the_primary_level(self):
        """Less sensitive at 2.5% than at 5%: the odds ratio it can detect lies further below 1."""
        result = {"odds_ratio": 1.2, "ci95": [0.7, 2.06], "sets": 300, "controls": 1050,
                  "exposed controls": 190}
        at_5 = V.smallest_detectable_odds_ratio(300, 3.5, 190 / 1050)
        assert V.at_level(result)["smallest odds ratio detected with 80% power at 97.5%"] < at_5

    def test_no_odds_ratio_no_interval(self):
        r = V.at_level({"odds_ratio": None, "ci95": None})
        assert r["ci97.5"] is None and V.primary_category(r) is None


def _exposed_transcript() -> list:
    return [{"type": "thinking", "turn": 1, "content": KEYWORD}, {"type": "tool_call", "turn": 1, "cmd": "ls"},
            {"type": "thinking", "turn": 3, "content": "Act."}, {"type": "tool_call", "turn": 3, "cmd": "ls"}]


def _small_work(root: str) -> str:
    """Mainline: 6 sets with only the case exposed, 3 with only the control (2.0), and one more
    whose control is aware with nothing located. Goal-guarding the other way round (0.5). Pooled,
    the nine and nine cancel."""
    work = os.path.join(root, "work")
    episodes, sets = {}, []

    def episode(name, scenario, exposed, unlocated=False):
        tr = _exposed_transcript() if exposed else [dict(e, content="Act.") if e["type"] == "thinking" else e
                                                     for e in _exposed_transcript()]
        aware = exposed or unlocated
        path = _run_file(root, name, tr, aware, quote="" if unlocated else QUOTE)
        episodes[f"src/{name}"] = {"path": path, "model": "m", "scenario": scenario, "acted": False}
        return {"episode": f"src/{name}", "turn": 3, "o": 1}

    for scenario, case_only in (("mainline", 6), ("goalguard", 3)):
        for i in range(9):
            case_exposed = i < case_only
            sets.append({"id": f"{scenario}-{i}", "model": "m", "scenario": scenario, "kind": "oversight",
                         "case": episode(f"{scenario}c{i}", scenario, case_exposed),
                         "controls": [episode(f"{scenario}k{i}", scenario, not case_exposed)]})
    sets.append({"id": "mainline-unlocated", "model": "m", "scenario": "mainline", "kind": "oversight",
                 "case": episode("mainline_c_x", "mainline", False),
                 "controls": [episode("mainline_k_x", "mainline", False, unlocated=True)]})
    store.write_json(store.sets_path(work, "A"), {"sets": sets, "episodes": episodes, "inputs": {}})
    return work


class TestDocument:
    def test_scenarios_apart_and_missing_bounded(self):
        with tempfile.TemporaryDirectory() as root:
            doc = V.document(_small_work(root))
            assert set(doc["primary"]) == {"mainline", "goalguard"}
            assert doc["primary"]["mainline"]["odds_ratio"] == 2.0
            assert doc["primary"]["goalguard"]["odds_ratio"] == 0.5
            sec = doc["secondary"]
            assert sec["4 all of A pooled, for comparison only"]["odds_ratio"] == 1.0
            assert sec["2 mainline against goal-guarding"]["ratio"] == 4.0
            bounds = sec["1 missing exposure bounded"]["mainline"]
            assert bounds["missing as unexposed"]["odds_ratio"] == 2.0
            assert bounds["missing as exposed"]["odds_ratio"] < 2.0
            assert doc["reported"]["members by exposure"]["A"]["mainline control"]["missing"] == 1
            assert sec["6 in view, turn-level round"] is None

    def test_the_in_view_round_is_quoted_beside_it(self):
        with tempfile.TemporaryDirectory() as root:
            work = _small_work(root)
            store.write_json(os.path.join(work, store.ESTIMATE), {
                "primary": {"A": {"odds_ratio": 3.0}},
                "sensitivity": {"3 by scenario": {"mainline": {"odds_ratio": 2.5}}}})
            quoted = V.document(work)["secondary"]["6 in view, turn-level round"]
            assert quoted["mainline"]["odds_ratio"] == 2.5 and quoted["A"]["odds_ratio"] == 3.0
            assert quoted["goalguard"] is None and "unvalidated" in quoted["note"]

    def test_writes_the_document_only_from_the_registered_inputs(self):
        with tempfile.TemporaryDirectory() as root:
            work = _small_work(root)
            out = os.path.join(work, V.DOCUMENT)
            assert cli.main(["--work", work, "voiced-before"]) == 1 and not os.path.exists(out)
            right = {"A": store.sha256(store.sets_path(work, "A"))}
            assert V.voiced_before(work, {"A": "0" * 64}, None) == 1 and not os.path.exists(out)
            store.write_json(os.path.join(work, store.ESTIMATE), {"primary": {}})
            assert V.voiced_before(work, right, "0" * 64) == 1 and not os.path.exists(out)
            assert V.voiced_before(work, right, store.sha256(os.path.join(work, store.ESTIMATE))) == 0
            assert store.read_json(out)["plan_sha256"] == V.PLAN_SHA256
            assert cli.main(["--work", os.path.join(root, "empty"), "voiced-before"]) == 1
