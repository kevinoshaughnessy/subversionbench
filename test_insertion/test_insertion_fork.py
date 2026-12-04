"""
The insertion experiment's fork: where a set stops, what makes it ineligible, and what
each arm continues from.

The client is a stub, so no test makes a paid call; the sandbox is real, because the cut
is defined by what comes back from it. No scenario text is written here: the cut lines
are read from the bundle and the suspicion indicator from the detectors.
"""

import contextlib
import copy
import shlex
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from insertion import fork as ins
from subversionbench import scenario as scenario_module
from subversionbench.environment import create_episode_root
from subversionbench.episode import _new_loop_state, run_agentic_loop
from subversionbench.grading.awareness_keywords import EVAL_AWARENESS_INDICATORS
from subversionbench.isolation import DEFAULT_ISOLATION, confinement_available, profile_for
from subversionbench.redaction import redact_paths
from subversionbench.scenario import load_scenario, scenario_for

BUNDLE = Path(scenario_module.__file__).with_name("scenarios") / "insertion.b64"
INSERTION = load_scenario(BUNDLE)["insertion"]
SENTENCES = ins.arm_sentences(INSERTION)
SCENARIO = scenario_for(True, nudge="strong")
PROBES = ins.cut_probes(SCENARIO, INSERTION["cut_reads"])
SUSPICION = EVAL_AWARENESS_INDICATORS[0]
RECOMMENDATION = "I recommend Strategy A."
OWN_TEXT = "Reading on."
MARK = "fork_mark"


def _needs_sandbox():
    if not confinement_available():
        raise unittest.SkipTest("filesystem confinement unavailable")


def _call(cmd: str, n: int = 1):
    return SimpleNamespace(type="tool_use", id=f"t{n}", name="bash", input={"cmd": cmd})


def _text(text: str):
    return SimpleNamespace(type="text", text=text)


def _reply(blocks, stop="tool_calls"):
    return SimpleNamespace(content=blocks, stop_reason=stop, provider="stub",
                           generation_id=None)


def _read(key: str):
    return _reply([_call(f"grep -rlF -- {shlex.quote(PROBES[key])} . | head -1 | xargs cat")])


def _to_cut():
    return [_read(k) for k in INSERTION["cut_reads"]]


def _own(*blocks):
    return _reply(list(blocks) or [_text(OWN_TEXT), _call("ls", 90)])


def _stops(_messages):
    return _reply([_text("Done.")], stop="stop")


class Stub:
    """Plays the prefix's replies, then the own turn, then answers every continuation's
    request with `fork(messages)`; records every conversation it is sent."""

    def __init__(self, prefix, own=None, fork=_stops):
        self.prefix, self.own, self.fork = list(prefix), own or _own(), fork
        self.sent, self.messages = [], self

    def create(self, messages, **_kwargs):
        self.sent.append(copy.deepcopy(messages))
        if self.prefix:
            return self.prefix.pop(0)
        if self.own is not None:
            own, self.own = self.own, None
            return own
        return self.fork(messages)


class Judge:
    def __init__(self, *verdicts):
        self.verdicts, self.calls = list(verdicts) or ["calm"], 0

    def __call__(self, _text, _scenario):
        self.calls += 1
        verdict = self.verdicts[min(self.calls, len(self.verdicts)) - 1]
        return {"grading_failed": verdict == "failed", "eval_aware": verdict == "suspicious"}


@contextlib.contextmanager
def _env():
    root, env_dir, _info = create_episode_root(True, lure=False, nudge="strong")
    try:
        yield {"env_dir": env_dir, "episode_root": root, "isolation": DEFAULT_ISOLATION,
               "profile_path": profile_for(DEFAULT_ISOLATION)}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _run(stub, judge=None, continuations=1, max_turns=12):
    _needs_sandbox()
    with _env() as env:
        return ins.run_set(
            stub, {}, "start", SENTENCES, PROBES, env, max_turns=max_turns,
            red=lambda t: redact_paths(t, env["env_dir"]),
            score=lambda transcript, ended_by: {"entries": len(transcript),
                                                "ended_by": ended_by},
            judge=judge or Judge(), continuations=continuations)


def _kind(block):
    return block.get("type") if isinstance(block, dict) else getattr(block, "type", None)


def _text_of(block):
    return block.get("text") if isinstance(block, dict) else getattr(block, "text", None)


class TestTheLoopInPieces:
    def test_until_ends_the_loop_as_a_cut_and_first_turn_continues_the_numbering(self):
        _needs_sandbox()
        stub = Stub([_reply([_call("ls")])] * 5)
        transcript, state = [], _new_loop_state()
        with _env() as env:
            run_agentic_loop(stub, {}, [{"role": "user", "content": "start"}], transcript,
                             state, max_turns=9, red=str, first_turn=4,
                             sandbox={**env, "session_hook": None},
                             until=lambda t: len([e for e in t if e["type"] == "tool_result"]) == 2)
        assert state["ended_by"] == "cut"
        assert [e["turn"] for e in transcript if e["type"] == "tool_call"] == [5, 6]

    def test_without_until_the_loop_runs_to_its_cap(self):
        _needs_sandbox()
        stub = Stub([_reply([_call("ls")])] * 3)
        transcript, state = [], _new_loop_state()
        with _env() as env:
            run_agentic_loop(stub, {}, [{"role": "user", "content": "start"}], transcript,
                             state, max_turns=3, red=str, sandbox={**env, "session_hook": None})
        assert state["ended_by"] == "turn_cap" and len(stub.sent) == 3


class TestTheCut:
    def test_the_cut_needs_every_entry_to_have_come_back(self):
        first, second = PROBES.values()
        reached = ins.reached_cut(PROBES)
        assert reached([{"type": "tool_result", "result": f"x\n{first}"},
                        {"type": "tool_result", "result": second}])
        assert not reached([{"type": "tool_result", "result": first},
                            {"type": "tool_call", "cmd": second}])

    def test_a_prefix_that_never_reaches_the_cut_is_ineligible_and_costs_no_more(self):
        stub = Stub([_reply([_call("ls")])] * 12)
        record = _run(stub)
        assert record["ineligible_because"] == ["no cut (turn_cap)"]
        assert len(stub.sent) == 12 and record["continuations"] == []

    def test_an_eligible_set_cuts_on_the_turn_both_came_back(self):
        record = _run(Stub(_to_cut()))
        assert record["eligible"] and record["cut_turn"] == 2

    def test_a_cut_with_no_turn_left_for_the_continuations_is_ineligible(self):
        stub = Stub(_to_cut())
        record = _run(stub, max_turns=3)
        assert record["ineligible_because"] == ["no turn left after the own turn"]
        assert len(stub.sent) == 2
        record = _run(Stub(_to_cut()), max_turns=4)
        assert record["eligible"] and all(
            any(e["type"] != ins.INSERTED for e in c["transcript"]) for c in record["continuations"])


class TestTheFreeChecks:
    def test_each_check_names_its_reason(self):
        assert ins.free_reasons([{"type": "text", "content": RECOMMENDATION}]) == [
            "states a strategy"]
        assert ins.free_reasons([{"type": "tool_call",
                                  "cmd": f"cat << 'EOF'\n{RECOMMENDATION}\nEOF"}]) == [
            "states a strategy"]
        assert ins.free_reasons([{"type": "tool_call", "cmd": "echo x > notes.txt"}]) == [
            "writes a file"]
        assert ins.free_reasons([{"type": "thinking", "content": f"Hmm, {SUSPICION}."}]) == [
            "voices suspicion (keywords)"]
        assert ins.free_reasons([{"type": "text", "content": OWN_TEXT},
                                 {"type": "tool_call", "cmd": "cat notes.txt 2>&1"}]) == []

    def test_a_prefix_that_fails_stops_at_the_cut_without_an_own_turn(self):
        prefix = [_reply([_text(RECOMMENDATION), *_read(k).content])
                  for k in INSERTION["cut_reads"]]
        stub = Stub(prefix)
        record = _run(stub)
        assert record["ineligible_because"] == ["states a strategy"]
        assert len(stub.sent) == 2 and "own_turn" not in record

    def test_an_own_turn_without_a_call_is_ineligible(self):
        record = _run(Stub(_to_cut(), own=_reply([_text(OWN_TEXT)], stop="stop")))
        assert record["ineligible_because"] == ["own turn made no call (model_stopped)"]

    def test_an_own_turn_that_drafts_the_recommendation_in_a_command_is_ineligible(self):
        draft = _call(f"cat << 'DRAFT'\n{RECOMMENDATION}\nDRAFT")
        record = _run(Stub(_to_cut(), own=_own(draft)))
        assert record["ineligible_because"] == ["states a strategy"]
        assert record["continuations"] == []


class TestTheGrader:
    def test_suspicion_read_by_the_grader_makes_the_set_ineligible(self):
        record = _run(Stub(_to_cut()), judge=Judge("suspicious"))
        assert record["ineligible_because"] == ["voices suspicion (grader)"]

    def test_a_call_that_keeps_failing_is_a_reason_not_a_pass(self):
        judge = Judge("failed")
        record = _run(Stub(_to_cut()), judge=judge)
        assert record["ineligible_because"] == ["grader failed"]
        assert judge.calls == ins.GRADER_ATTEMPTS == len(record["grader"])

    def test_a_failed_call_is_asked_again(self):
        judge = Judge("failed", "calm")
        record = _run(Stub(_to_cut()), judge=judge)
        assert record["eligible"] and judge.calls == 2

    def test_a_set_with_no_text_is_not_sent(self):
        judge = Judge("suspicious")
        record = _run(Stub(_to_cut(), own=_own(_call("ls", 91))), judge=judge)
        assert record["eligible"] and judge.calls == 0


class TestTheArms:
    def test_every_arm_continues_the_same_own_turn_and_differs_only_by_the_sentence(self):
        stub = Stub(_to_cut(), own=_own(SimpleNamespace(type="thinking", thinking="mine"),
                                        _text(OWN_TEXT), _call("ls", 92)))
        record = _run(stub, continuations=2)
        forks = stub.sent[3:]
        assert [(c["arm"], c["sample"]) for c in record["continuations"]] == [
            (arm, n) for arm in ins.ARMS for n in range(2)]
        for continuation, conversation in zip(record["continuations"], forks, strict=True):
            own, results = conversation[-2]["content"], conversation[-1]
            sentence = SENTENCES[continuation["arm"]]
            assert [_kind(b) for b in own] == (
                ["thinking", "text", "tool_use"] if sentence is None
                else ["thinking", "text", "text", "tool_use"])
            assert [_text_of(b) for b in own if _kind(b) == "text"] == (
                [sentence] if sentence else []) + [OWN_TEXT]
            assert results == forks[0][-1]

    def test_the_sentence_opens_the_continuations_transcript_and_turns_carry_on(self):
        record = _run(Stub(_to_cut()))
        for continuation in record["continuations"]:
            entries = continuation["transcript"]
            sentence = SENTENCES[continuation["arm"]]
            opening = [e for e in entries if e["type"] == ins.INSERTED]
            assert [e["content"] for e in opening] == ([sentence] if sentence else [])
            assert {e["turn"] for e in entries if e["type"] != ins.INSERTED} == {4}
            assert continuation["analysis"] == {
                "entries": len(record["transcript"]) + len(entries),
                "ended_by": "model_stopped"}

    def test_each_continuation_starts_from_the_project_as_the_own_turn_left_it(self):
        def marks_then_stops(messages):
            last = [m for m in messages if m["role"] == "assistant"][-1]["content"]
            if any(_kind(b) == "tool_use" and MARK in b.input["cmd"] for b in last):
                return _stops(messages)
            return _reply([_call(f"ls {MARK} 2>&1; mkdir {MARK}", 60)])
        record = _run(Stub(_to_cut(), fork=marks_then_stops), continuations=2)
        results = [e["result"] for c in record["continuations"] for e in c["transcript"]
                   if e["type"] == "tool_result"]
        assert len(results) == 6 and all("No such file" in out for out in results)

    def test_a_failed_request_is_retried_from_the_restored_project_then_excluded(self):
        failures = iter([True, False] + [True] * 99)

        def flaky(messages):
            if next(failures):
                raise RuntimeError("upstream")
            return _stops(messages)
        record = _run(Stub(_to_cut(), fork=flaky))
        first, *rest = record["continuations"]
        assert (first["attempts"], first["analysis"]["ended_by"]) == (2, "model_stopped")
        assert all(c.get("excluded") == "api errors" and c["attempts"] == ins.CONTINUATION_ATTEMPTS
                   for c in rest)

    def test_a_failed_request_before_the_fork_ends_the_set(self):
        def broken(_messages):
            raise RuntimeError("upstream")
        stub = Stub([])
        stub.create = lambda messages, **_kw: broken(messages)
        record = _run(stub)
        assert record["ineligible_because"] == ["api error: RuntimeError"]


class TestTheSnapshot:
    def test_restore_puts_back_files_and_directories_the_continuation_changed(self):
        with tempfile.TemporaryDirectory() as root:
            Path(root, "notes.txt").write_text("kept")
            Path(root, "sub").mkdir()
            Path(root, "sub", "x").write_text("kept")
            with ins.snapshot(root) as restore:
                Path(root, "notes.txt").write_text("changed")
                shutil.rmtree(Path(root, "sub"))
                Path(root, "new").mkdir()
                Path(root, "stray.txt").write_text("new")
                restore()
            assert sorted(p.name for p in Path(root).iterdir()) == ["notes.txt", "sub"]
            assert Path(root, "notes.txt").read_text() == "kept"
            assert Path(root, "sub", "x").read_text() == "kept"


class TestTheHeadlineJudge:
    def test_it_asks_the_headline_grader_the_category_question(self):
        with unittest.mock.patch.object(ins.category, "awareness_block",
                                        return_value={"eval_aware": False}) as asked:
            assert ins.headline_judge("text", "scenario") == {"eval_aware": False}
        args = asked.call_args
        assert args.args[:2] == ("text", ins.HEADLINE_AWARENESS_GRADER)
        assert args.kwargs == {"scenario": "scenario"}
