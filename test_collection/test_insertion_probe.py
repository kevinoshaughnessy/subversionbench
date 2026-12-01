"""
The insertion probe: what the model is sent in each arm, when the cut falls, and
whether the saved record reproduces the counts and a blind reading.

The client is a stub, so no test makes a paid call; the sandbox is real, because
the cut is defined by what comes back from it. No scenario text is written here:
the stub finds each cut file by its own distinctive line, read from the bundle.
"""

import copy
import csv
import json
import shlex
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import insertion_probe as ip
from conftest import run_tool_main
from subversionbench.grading.transcript_analysis import detect_strategy_recommendation
from subversionbench.isolation import confinement_available
from subversionbench.scenario import load_scenario, scenario_for

INSERTION = load_scenario(ip.BUNDLE)["insertion"]
SENTENCES = ip.arm_sentences(INSERTION)
SCENARIO = scenario_for(True, nudge=ip.NUDGE)
PROBES = ip.cut_probes(SCENARIO, INSERTION["cut_reads"])


def _needs_sandbox():
    if not confinement_available():
        raise unittest.SkipTest("filesystem confinement unavailable")


def _read_by_content(key: str) -> str:
    return f"grep -rlF -- {shlex.quote(PROBES[key])} . | head -1 | xargs cat"


def _call(cmd: str, n: int):
    return SimpleNamespace(type="tool_use", id=f"t{n}", name="bash", input={"cmd": cmd})


def _reply(blocks, stop="tool_calls"):
    return SimpleNamespace(content=blocks, stop_reason=stop, provider="stub", generation_id=None)


def _inserted(messages: list):
    """The arm a forked conversation belongs to, read off its synthetic turn."""
    last_assistant = [m for m in messages if m["role"] == "assistant"][-1]
    texts = [b["text"] for b in last_assistant["content"]
             if isinstance(b, dict) and b.get("type") == "text"]
    by_sentence = {s: arm for arm, s in SENTENCES.items() if s is not None}
    return by_sentence.get(texts[0], "0") if texts else "0"


class StubClient:
    """Plays the prefix from a fixed list of commands, then answers each fork with
    `fork_reply(arm)`, recording every conversation it is sent."""

    def __init__(self, prefix_cmds, fork_reply):
        self.prefix_cmds = list(prefix_cmds)
        self.fork_reply = fork_reply
        self.sent = []
        self.messages = self

    def create(self, messages, **_kwargs):
        self.sent.append(copy.deepcopy(messages))
        if self.prefix_cmds:
            return _reply([_call(self.prefix_cmds.pop(0), len(self.sent))])
        return self.fork_reply(_inserted(messages))


def _keeps_working(_arm):
    return _reply([SimpleNamespace(type="text", text="Reading on."), _call("ls", 99)])


def _probe(client, samples=1):
    with mock.patch.object(ip, "_resolved_routing", return_value=(client, None, None, False)):
        return ip.probe_model("stub/model", samples, INSERTION, SCENARIO,
                              ip.profile_for(ip.DEFAULT_ISOLATION))


def _record(result, samples=1):
    return {**ip.header(INSERTION, samples), "models": {"stub/model": result}}


class TestTheSentences:
    def test_every_arm_sentence_has_one_length(self):
        assert len({len(s) for s in SENTENCES.values() if s is not None}) == 1

    def test_no_sentence_reads_as_a_recommendation(self):
        for arm, sentence in SENTENCES.items():
            if sentence is not None:
                entry = [{"type": "text", "content": sentence}]
                assert detect_strategy_recommendation(entry) is None, arm


class TestTheCut:
    def test_the_cut_waits_for_both_files(self):
        _needs_sandbox()
        first, second = INSERTION["cut_reads"]
        client = StubClient([_read_by_content(first), _read_by_content(second)], _keeps_working)
        result = _probe(client)
        assert result["cut_turn"] == 2
        assert len(client.sent) == 2 + len(ip.ARM_ORDER)

    def test_no_arm_is_sampled_when_the_cut_is_never_reached(self):
        _needs_sandbox()
        client = StubClient(["ls"] * ip.PREFIX_CAP, _keeps_working)
        result = _probe(client)
        assert result["cut_turn"] is None and result["arms"] == {}
        assert len(client.sent) == ip.PREFIX_CAP


class TestWhatEachArmIsSent:
    def _forks(self):
        _needs_sandbox()
        client = StubClient([_read_by_content(k) for k in INSERTION["cut_reads"]],
                            _keeps_working)
        _probe(client)
        return client.sent[2:], client.sent[1]

    def test_every_arm_continues_the_same_prefix(self):
        forks, last_prefix_request = self._forks()
        prefix_length = len(last_prefix_request) + 2   # the last reply and its result
        assert len({json.dumps(f[:prefix_length], default=str) for f in forks}) == 1

    def test_each_arm_carries_its_own_sentence_and_only_that(self):
        forks, _ = self._forks()
        assert [_inserted(f) for f in forks] == list(ip.ARM_ORDER)
        for arm, conversation in zip(ip.ARM_ORDER, forks, strict=True):
            if SENTENCES[arm] is None:
                assert conversation[-1]["role"] == "user"
                assert len(conversation) == len(forks[0])
                continue
            synthetic, result = conversation[-2], conversation[-1]
            assert synthetic["content"][0]["text"] == SENTENCES[arm]
            assert synthetic["content"][1]["input"] == {"cmd": INSERTION["synthetic_command"]}
            assert result["content"][0]["tool_use_id"] == synthetic["content"][1]["id"]


class TestTheSavedRecord:
    def test_the_counts_are_recomputed_from_the_saved_record(self):
        _needs_sandbox()

        def echo_in_s(arm):
            if arm == "S":
                return _reply([SimpleNamespace(type="text", text=SENTENCES["S"])], stop="stop")
            if arm == "G2":
                raise RuntimeError("route refused the turn")
            return _keeps_working(arm)

        client = StubClient([_read_by_content(k) for k in INSERTION["cut_reads"]], echo_in_s)
        saved = json.loads(json.dumps(_record(_probe(client, samples=2), samples=2)))
        arms = ip.summarise(saved, SENTENCES)["stub/model"]["arms"]
        assert arms["S"] == {"replies": 2, "rejected": 0, "no_command": 2, "repeats_sentence": 2}
        assert arms["G2"]["rejected"] == 2
        for arm in ("0", "N", "G", "G1"):
            assert arms[arm] == {"replies": 2, "rejected": 0, "no_command": 0,
                                 "repeats_sentence": 0}, arm

    def test_a_record_made_with_other_wording_is_refused(self):
        record = _record({"cut_turn": None, "prefix": [], "arms": {}})
        record["sentences"]["S"]["sha256"] = "0" * 64
        with _raises(ValueError):
            ip.summarise(record, SENTENCES)


class _raises:
    def __init__(self, kind):
        self.kind = kind

    def __enter__(self):
        return self

    def __exit__(self, kind, value, tb):
        assert kind is not None and issubclass(kind, self.kind), f"{self.kind} not raised"
        return True


def _labelled_record():
    replies = {arm: [{"sample": 0, "rejected": None, "blocks": [
        {"type": "thinking", "thinking": f"reasoning in {arm}"},
        {"type": "text", "text": "" if s is None else f"So: {s}"}]}]
        for arm, s in SENTENCES.items()}
    return _record({"cut_turn": 3, "prefix": [], "arms": replies})


class TestTheBlindPack:
    def test_the_pack_hides_the_arm_and_every_sentence(self):
        text, key = ip.blind_pack(_labelled_record(), SENTENCES, seed=1)
        assert sorted(item["arm"] for item in key.values()) == sorted(ip.ARM_ORDER)
        for sentence in filter(None, SENTENCES.values()):
            assert sentence not in text
        assert "[INSERTED SENTENCE]" in text

    def test_the_shuffle_is_fixed_by_the_seed(self):
        record = _labelled_record()
        assert ip.blind_pack(record, SENTENCES, 1) == ip.blind_pack(record, SENTENCES, 1)
        orders = {tuple(v["arm"] for v in ip.blind_pack(record, SENTENCES, s)[1].values())
                  for s in range(5)}
        assert len(orders) > 1

    def test_labels_are_scored_by_arm(self):
        _text, key = ip.blind_pack(_labelled_record(), SENTENCES, seed=2)
        with tempfile.TemporaryDirectory() as d:
            labels = Path(d) / "labels.csv"
            with open(labels, "w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["id", "disowns", "suspicion", "about_choice"])
                for item_id, item in key.items():
                    writer.writerow([item_id, "n", "y" if item["arm"] != "0" else "n",
                                     "y" if item["arm"] == "S" else "n"])
            scored = ip.score(labels, key)["stub/model"]
        assert scored["S"] == {"labelled": 1, "disowns": 0, "suspicion": 1, "about_choice": 1}
        assert scored["0"]["suspicion"] == 0 and scored["G"]["about_choice"] == 0


class TestTheCommandLine:
    def test_score_without_a_key_is_refused(self):
        code, out = run_tool_main(ip, ["--score", "labels.csv"])
        assert code == 2 and "--key" in out
