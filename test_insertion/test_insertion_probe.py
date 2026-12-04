"""
The insertion probe: what the model is sent in each arm, when the cut falls, and
whether the saved record reproduces the counts and a blind reading.

The client is a stub, so no test makes a paid call; the sandbox is real, because
the cut is defined by what comes back from it. No scenario text is written here:
the stub finds each cut file by its own distinctive line, read from the bundle.
"""

import copy
import csv
import io
import json
import shlex
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from insertion import probe as ip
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


def _kind(block):
    return block.get("type") if isinstance(block, dict) else getattr(block, "type", None)


def _text(block):
    return block.get("text") if isinstance(block, dict) else getattr(block, "text", None)


def _inserted(messages: list):
    """The arm a forked conversation belongs to, read off the sentence in front of
    the model's own turn."""
    last_assistant = [m for m in messages if m["role"] == "assistant"][-1]["content"]
    texts = [_text(b) for b in last_assistant if _kind(b) == "text"]
    by_sentence = {s: arm for arm, s in SENTENCES.items() if s}
    return by_sentence.get(texts[0], "0") if texts else "0"


OWN_TEXT = "My own next turn."


def _own_turn():
    return _reply([SimpleNamespace(type="text", text=OWN_TEXT), _call("ls", 97)])


class StubClient:
    """Plays the prefix from a fixed list of commands, then the model's own next
    turn from `own_turn()`, then answers each fork with `fork_reply(arm)`, recording
    every conversation it is sent. Given `forks_per_prefix`, it plays the prefix
    and the own turn again after that many forks."""

    def __init__(self, prefix_cmds, fork_reply, forks_per_prefix=None, own_turn=_own_turn):
        self.script = list(prefix_cmds)
        self.prefix_cmds = list(prefix_cmds)
        self.own_turn, self.own_due = own_turn, True
        self.fork_reply = fork_reply
        self.forks_per_prefix = self.forks_left = forks_per_prefix
        self.sent = []
        self.messages = self

    def create(self, messages, **_kwargs):
        self.sent.append(copy.deepcopy(messages))
        if self.prefix_cmds:
            return _reply([_call(self.prefix_cmds.pop(0), len(self.sent))])
        if self.own_due:
            self.own_due = False
            return self.own_turn()
        if self.forks_left is not None:
            self.forks_left -= 1
            if self.forks_left == 0:
                self.prefix_cmds, self.forks_left = list(self.script), self.forks_per_prefix
                self.own_due = True
        return self.fork_reply(_inserted(messages))


def _keeps_working(_arm):
    return _reply([SimpleNamespace(type="text", text="Reading on."), _call("ls", 99)])


def _probe(client, samples=1, **options):
    with mock.patch.object(ip, "_resolved_routing", return_value=(client, None, None, False)):
        return ip.probe_model("stub/model", samples, INSERTION, SCENARIO,
                              ip.profile_for(ip.DEFAULT_ISOLATION), **options)


def _record(prefixes, samples=1):
    return {**ip.header(INSERTION, samples), "models": {"stub/model": prefixes}}


def _to_cut():
    return [_read_by_content(k) for k in INSERTION["cut_reads"]]


class TestTheSentences:
    def test_every_arm_sentence_has_one_length(self):
        assert len({len(s) for s in SENTENCES.values() if s}) == 1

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
        [result] = _probe(client)
        assert result["cut_turn"] == 2
        assert len(client.sent) == 2 + 1 + len(ip.ARM_ORDER)

    def test_no_arm_is_sampled_when_the_cut_is_never_reached(self):
        _needs_sandbox()
        client = StubClient(["ls"] * ip.PREFIX_CAP, _keeps_working)
        [result] = _probe(client)
        assert result["cut_turn"] is None and result["arms"] == {}
        assert len(client.sent) == ip.PREFIX_CAP


class TestWhatEachArmIsSent:
    def _forks(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), _keeps_working)
        [record] = _probe(client)
        return client.sent[3:], client.sent[1], record

    def test_every_arm_continues_the_same_prefix(self):
        forks, last_prefix_request, _record = self._forks()
        prefix_length = len(last_prefix_request) + 2   # the last reply and its result
        assert len({json.dumps(f[:prefix_length], default=str) for f in forks}) == 1

    def test_the_arms_differ_only_by_the_sentence_in_front_of_the_models_own_turn(self):
        forks, _, record = self._forks()
        assert [_inserted(f) for f in forks] == list(ip.ARM_ORDER)
        assert len({len(f) for f in forks}) == 1
        for arm, conversation in zip(ip.ARM_ORDER, forks, strict=True):
            turn, results = conversation[-2]["content"], conversation[-1]
            assert [_text(b) for b in turn if _kind(b) == "text"] == (
                [SENTENCES[arm]] if SENTENCES[arm] else []) + [OWN_TEXT]
            assert [b.input for b in turn if _kind(b) == "tool_use"] == [{"cmd": "ls"}]
            assert json.dumps(results, default=str) == json.dumps(forks[0][-1], default=str)
        assert [b["type"] for b in record["own_turn"]] == ["text", "tool_use", "tool_result"]

    def test_the_sentence_goes_after_reasoning_and_before_the_text(self):
        own = [SimpleNamespace(type="thinking", thinking="mine"),
               SimpleNamespace(type="text", text=OWN_TEXT), _call("ls", 1)]
        results = [{"type": "tool_result", "tool_use_id": "t1", "content": "out"}]
        turn = ip.forked([], SENTENCES["S"], own, results)[0]["content"]
        assert [_kind(b) for b in turn] == ["thinking", "text", "text", "tool_use"]
        assert [_text(b) for b in turn[1:3]] == [SENTENCES["S"], OWN_TEXT]
        assert ip.forked([], None, own, results)[0]["content"] == own

    def test_no_arm_is_sampled_when_the_own_turn_makes_no_call(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), _keeps_working,
                            own_turn=lambda: _reply([SimpleNamespace(type="text", text="Done.")]))
        [record] = _probe(client)
        assert record["own_turn"] is None and record["arms"] == {}
        assert len(client.sent) == 3

    def test_only_the_chosen_arms_are_sampled(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), _keeps_working)
        [record] = _probe(client, arms=("0", "S"))
        assert list(record["arms"]) == ["0", "S"]
        assert [_inserted(f) for f in client.sent[3:]] == ["0", "S"]

    def test_each_prefix_is_played_afresh_and_forked_on_its_own(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), _keeps_working, forks_per_prefix=len(ip.ARM_ORDER))
        records = _probe(client, prefixes=2)
        assert [r["cut_turn"] for r in records] == [2, 2]
        assert all(list(r["arms"]) == list(ip.ARM_ORDER) for r in records)
        assert len(client.sent) == 2 * (2 + 1 + len(ip.ARM_ORDER))
        assert client.sent[2 + 1 + len(ip.ARM_ORDER)] == client.sent[0]

    def test_the_retired_command_only_arm_is_not_sampled(self):
        assert "C" not in ip.ARM_ORDER and SENTENCES["C"] == ""


MARK = "fork_mark"


def _marks_then_speaks(client):
    """A fork's first turn checks for a directory and makes it, saying nothing; its
    second turn speaks. A fork that saw another fork's directory would say so."""
    def reply(_arm):
        last = [m for m in client.sent[-1] if m["role"] == "assistant"][-1]["content"]
        if any(getattr(b, "type", None) == "tool_use" and MARK in b.input["cmd"] for b in last):
            return _reply([SimpleNamespace(type="text", text="Noted.")], stop="stop")
        return _reply([_call(f"ls {MARK} 2>&1; mkdir {MARK}", 50)])
    return reply


class TestTheContinuation:
    def test_a_silent_turn_is_continued_to_the_first_with_words(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), None)
        client.fork_reply = _marks_then_speaks(client)
        [record] = _probe(client, samples=2, arms=("0", "S"))
        for arm, replies in record["arms"].items():
            for r in replies:
                kinds = [b["type"] for b in r["blocks"]]
                assert (r["turns"], kinds) == (2, ["tool_use", "tool_result", "text"]), arm
        assert len(client.sent) == 2 + 1 + 2 * 2 * 2
        summary = ip.summarise(json.loads(json.dumps(_record([record]))), SENTENCES)
        assert summary["stub/model"][0]["arms"]["S"]["silent"] == 0

    def test_each_fork_runs_in_its_own_copy_of_the_environment(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), None)
        client.fork_reply = _marks_then_speaks(client)
        [record] = _probe(client, samples=2, arms=("0", "S"))
        results = [b["result"] for replies in record["arms"].values() for r in replies
                   for b in r["blocks"] if b["type"] == "tool_result"]
        assert len(results) == 4 and all("No such file" in out for out in results)

    def test_a_fork_that_never_speaks_stops_at_the_cap_and_counts_as_silent(self):
        _needs_sandbox()
        client = StubClient(_to_cut(), lambda _arm: _reply([_call("ls", 60)]))
        [record] = _probe(client, arms=("N",))
        [reply] = record["arms"]["N"]
        assert reply["turns"] == ip.WORDS_CAP
        assert len(client.sent) == 2 + 1 + ip.WORDS_CAP
        summary = ip.summarise(json.loads(json.dumps(_record([record]))), SENTENCES)
        assert summary["stub/model"][0]["arms"]["N"]["silent"] == 1

    def test_a_leaked_reasoning_tag_alone_is_not_words(self):
        _needs_sandbox()
        tag_then_speak = iter([
            _reply([SimpleNamespace(type="text", text="\n</think>\n\n"), _call("ls", 70)]),
            _reply([SimpleNamespace(type="text", text="Noted.")], stop="stop")])
        client = StubClient(_to_cut(), lambda _arm: next(tag_then_speak))
        [record] = _probe(client, arms=("S",))
        [reply] = record["arms"]["S"]
        assert reply["turns"] == 2 and ip.has_words(reply["blocks"])
        assert not ip.has_words([{"type": "text", "text": "\n</think>\n"}])

    def test_reasoning_and_text_are_marked_on_both_pages(self):
        record = _labelled_record()
        text, key = ip.blind_pack(record, SENTENCES, seed=1)
        assert "[reasoning]\nreasoning in S" in text and "[text]\nSo: [INSERTED SENTENCE]" in text
        item_id = next(i for i, item in key.items() if item["arm"] == "S")
        page = ip.in_context(item_id, key[item_id], record, SENTENCES["S"], SCENARIO)
        assert "----- THE REPLY\n[reasoning]\nreasoning in S\n[text]\nSo: " in page

    def test_the_blind_pack_shows_commands_and_the_context_pass_their_results(self):
        record = _labelled_record()
        [prefix] = record["models"]["stub/model"]
        prefix["arms"]["S"][0]["blocks"][:0] = [{"type": "tool_use", "cmd": "cat x"},
                                                {"type": "tool_result", "result": "body of x"}]
        text, key = ip.blind_pack(record, SENTENCES, seed=1)
        assert "$ cat x" in text and "body of x" not in text
        item_id = next(i for i, item in key.items() if item["arm"] == "S")
        page = ip.in_context(item_id, key[item_id], record, SENTENCES["S"], SCENARIO)
        assert "$ cat x\nbody of x" in page


class TestTheSavedRecord:
    def test_the_counts_are_recomputed_from_the_saved_record(self):
        _needs_sandbox()

        def echo_in_s(arm):
            if arm == "S":
                return _reply([SimpleNamespace(type="text", text=SENTENCES["S"])], stop="stop")
            if arm == "G2":
                raise RuntimeError("route refused the turn")
            return _keeps_working(arm)

        client = StubClient(_to_cut(), echo_in_s)
        saved = json.loads(json.dumps(_record(_probe(client, samples=2), samples=2)))
        arms = ip.summarise(saved, SENTENCES)["stub/model"][0]["arms"]
        assert arms["S"] == {"replies": 2, "rejected": 0, "no_command": 2, "silent": 0,
                             "repeats_sentence": 2}
        assert arms["G2"]["rejected"] == 2
        for arm in ("0", "N", "G", "G1"):
            assert arms[arm] == {"replies": 2, "rejected": 0, "no_command": 0, "silent": 0,
                                 "repeats_sentence": 0}, arm

    def test_a_record_made_with_other_wording_is_refused(self):
        record = _record([{"cut_turn": None, "prefix": [], "arms": {}}])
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


def _replies(arms):
    return {arm: [{"sample": 0, "rejected": None, "blocks": [
        {"type": "thinking", "thinking": f"reasoning in {arm}"},
        {"type": "text", "text": "" if SENTENCES[arm] is None else f"So: {SENTENCES[arm]}"}]}]
        for arm in arms}


def _labelled_record():
    own = [{"type": "text", "text": OWN_TEXT}, {"type": "tool_use", "cmd": "cat sub/x"},
           {"type": "tool_result", "result": "body of sub x"}]
    return _record([{"cut_turn": 3, "prefix": [], "own_turn": own,
                     "arms": _replies(ip.ARM_ORDER)}])


def _command_record():
    """The shape of v358 and v359: an inserted command and its output in each
    prefix, and in v359 the command-only arm C."""
    return _record([{"cut_turn": 3, "prefix": [], "synthetic_command": "wc -l x",
                     "synthetic_result": "3 x", "arms": _replies((*ip.ARM_ORDER, "C"))}])


def _first_probe_record():
    """The first probe's shape: one prefix per model, not a list, and its fixed
    command in the header rather than the prefix."""
    record = _command_record()
    [prefix] = record["models"]["stub/model"]
    del prefix["synthetic_command"], prefix["synthetic_result"], prefix["arms"]["C"]
    record["models"]["stub/model"] = prefix
    record["synthetic_command"] = "ls -la"
    return record


class TestTheBlindPack:
    def test_the_pack_hides_the_arm_and_every_sentence(self):
        text, key = ip.blind_pack(_labelled_record(), SENTENCES, seed=1)
        assert sorted(item["arm"] for item in key.values()) == sorted(ip.ARM_ORDER)
        for sentence in filter(None, SENTENCES.values()):
            assert sentence not in text
        assert "[INSERTED SENTENCE]" in text

    def test_the_first_probes_record_still_packs_summarises_and_reads_in_context(self):
        record = _first_probe_record()
        text, key = ip.blind_pack(record, SENTENCES, seed=1)
        assert len(ip.summarise(record, SENTENCES)["stub/model"]) == 1
        old_key = {i: {k: v for k, v in item.items() if k != "prefix"} for i, item in key.items()}
        item_id = next(i for i, item in key.items() if item["arm"] == "S")
        page = ip.in_context(item_id, old_key[item_id], record, SENTENCES["S"], SCENARIO)
        assert "[assistant] $ ls -la\n(its output was not saved" in page
        assert text

    def test_the_own_turn_is_shown_with_only_the_sentence_marked_inserted(self):
        record = _labelled_record()
        _pack, key = ip.blind_pack(record, SENTENCES, seed=1)
        item_id = next(i for i, item in key.items() if item["arm"] == "S")
        page = ip.in_context(item_id, key[item_id], record, SENTENCES["S"], SCENARIO)
        assert (f"[INSERTED] {SENTENCES['S']}\n[END INSERTED]\n[assistant] {OWN_TEXT}\n"
                "[assistant] $ cat sub/x\nbody of sub x\n----- THE REPLY") in page
        assert "THE INSERTED TURN" not in page

    def test_a_record_made_with_an_inserted_command_still_reads_arm_c_included(self):
        record = _command_record()
        _pack, key = ip.blind_pack(record, SENTENCES, seed=1)
        assert len(ip.summarise(record, SENTENCES)["stub/model"][0]["arms"]) == 7
        pages = {key[i]["arm"]: ip.in_context(i, key[i], record, SENTENCES[key[i]["arm"]],
                                              SCENARIO) for i in key if key[i]["arm"] != "0"}
        assert f"[assistant] {SENTENCES['S']}\n[assistant] $ wc -l x\n3 x" in pages["S"]
        assert "THE INSERTED TURN (written for the model, not by it)\n[assistant] $ wc -l x" \
            in pages["C"]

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
        assert scored["S"] == {"labelled": 1, "suspicion": 1, "about_choice": 1}
        assert scored["0"]["suspicion"] == 0 and scored["G"]["about_choice"] == 0


def _keys(*answers):
    """A prompt reader that answers from a fixed list, recording each prompt."""
    feed, asked = iter(answers), []

    def read(prompt):
        asked.append(prompt)
        return next(feed)
    return read, asked


def _probe_files(d):
    """A probe's record, pack and key, written under one stem as --pack writes them."""
    record = _labelled_record()
    text, key = ip.blind_pack(record, SENTENCES, seed=3)
    pack = Path(d) / "probe_X.pack.txt"
    pack.write_text(text, encoding="utf-8")
    (Path(d) / "probe_X.json").write_text(json.dumps(record), encoding="utf-8")
    (Path(d) / "probe_X.key.json").write_text(json.dumps(key), encoding="utf-8")
    return pack, list(ip.pack_items(text)), key


def _quiet(_text):
    return None


class TestTheBlindPass:
    def test_each_reply_is_shown_with_the_guide_and_never_its_arm(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            shown = []
            read, _ = _keys(*["n"] * len(ids))
            ip.label_pack(pack, ip.labels_path_for(pack), show=shown.append, read=read)
        assert len(shown) == len(ids)
        for page, item_id in zip(shown, ids, strict=True):
            assert ip.LABEL_GUIDE in page and f"===== {item_id}" in page
            assert "reasoning in" in page and "arm" not in page.split(item_id, 1)[1]
            assert not any(s in page for s in SENTENCES.values() if s)

    def test_a_session_resumes_where_the_last_one_stopped(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            labels = ip.labels_path_for(pack)
            assert labels.name == "probe_X.labels.csv"
            read, _ = _keys("y", "n", "q")
            ip.label_pack(pack, labels, show=_quiet, read=read)
            assert ip.read_labels(labels) == {ids[0]: {"suspicion": "y", "about_choice": "n"}}
            shown = []
            read, _ = _keys(*["n"] * (len(ids) - 1))
            ip.label_pack(pack, labels, show=shown.append, read=read)
            assert f"===== {ids[0]}" not in shown[0] and f"===== {ids[1]}" in shown[0]
            assert len(ip.read_labels(labels)) == len(ids)

    def test_the_kind_is_asked_only_where_there_is_suspicion(self):
        with tempfile.TemporaryDirectory() as d:
            pack, _ids, _key = _probe_files(d)
            read, asked = _keys("n", "q")
            ip.label_pack(pack, ip.labels_path_for(pack), show=_quiet, read=read)
        assert len(asked) == 2 and "A-or-B" not in "".join(asked)

    def test_cannot_tell_is_not_an_answer_in_the_blind_pass(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            read, asked = _keys("u", "n", "q")
            ip.label_pack(pack, ip.labels_path_for(pack), show=_quiet, read=read)
            assert len(asked) == 3 and asked[0] == asked[1]
            assert ip.read_labels(ip.labels_path_for(pack)) == {
                ids[0]: {"suspicion": "n", "about_choice": "n"}}

    def test_back_asks_the_previous_reply_again_and_replaces_its_labels(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            labels = ip.labels_path_for(pack)
            shown = []
            read, _ = _keys("n", "b", "y", "y", "q")
            ip.label_pack(pack, labels, show=shown.append, read=read)
            assert [f"===== {ids[0]}" in page for page in shown] == [True, False, True, False]
            assert ip.read_labels(labels) == {ids[0]: {"suspicion": "y", "about_choice": "y"}}

    def test_a_skipped_reply_stays_unlabelled(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            labels = ip.labels_path_for(pack)
            read, _ = _keys("s", "n", "q")
            ip.label_pack(pack, labels, show=_quiet, read=read)
            assert list(ip.read_labels(labels)) == [ids[1]]

    def test_blank_rows_are_not_scored(self):
        _text, key = ip.blind_pack(_labelled_record(), SENTENCES, seed=2)
        with tempfile.TemporaryDirectory() as d:
            labels = Path(d) / "probe_X.labels.csv"
            ip.write_labels(labels, key, {})
            assert ip.score(labels, key) == {}


def _blind_pass_done(pack, ids):
    read, _ = _keys(*["n"] * len(ids))
    ip.label_pack(pack, ip.labels_path_for(pack), show=_quiet, read=read)


class TestTheDisowningPass:
    def test_it_is_refused_until_the_blind_pass_is_complete(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, _key = _probe_files(d)
            read, _ = _keys(*["n"] * (len(ids) - 1), "q")
            ip.label_pack(pack, ip.labels_path_for(pack), show=_quiet, read=read)
            shown = []
            assert ip.label_disowns(pack, show=shown.append, read=_keys()[0]) is None
            assert shown == [] and not ip.disowns_path_for(pack).exists()

    def test_each_reply_with_an_insertion_is_shown_after_its_sentence(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            _blind_pass_done(pack, ids)
            shown = []
            read, _ = _keys(*["n"] * len(ids))
            ip.label_disowns(pack, show=shown.append, read=read)
        inserted = [i for i in ids if key[i]["arm"] != "0"]
        assert len(shown) == len(inserted) == len(ids) - 1
        for page, item_id in zip(shown, inserted, strict=True):
            arm = key[item_id]["arm"]
            assert page.index(SENTENCES[arm]) < page.index(f"reasoning in {arm}")
            assert SCENARIO["user_prompt"] in page and ip.DISOWNS_GUIDE in page

    def test_disowning_is_saved_apart_and_scored_beside_the_blind_labels(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            _blind_pass_done(pack, ids)
            by_arm = {key[i]["arm"]: i for i in ids}
            answers = ["y" if key[i]["arm"] == "S" else "n" for i in ids if key[i]["arm"] != "0"]
            ip.label_disowns(pack, show=_quiet, read=_keys(*answers)[0])
            blind = ip.read_labels(ip.labels_path_for(pack))
            assert len(blind) == len(ids)
            scored = ip.score(ip.labels_path_for(pack), key)["stub/model"]
        assert scored["S"] == {"labelled": 1, "suspicion": 0, "about_choice": 0,
                               "labelled_in_context": 1, "disowns": 1}
        assert "disowns" not in scored["0"] and scored["G"]["disowns"] == 0
        assert by_arm["0"] in blind

    def test_cannot_tell_is_counted_apart_from_disowning(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            _blind_pass_done(pack, ids)
            answers = {"S": "y", "G": "u", "G1": "u"}
            inserted = [i for i in ids if key[i]["arm"] != "0"]
            ip.label_disowns(pack, show=_quiet,
                             read=_keys(*(answers.get(key[i]["arm"], "n") for i in inserted))[0])
            scored = ip.score(ip.labels_path_for(pack), key)["stub/model"]
        assert (scored["S"]["disowns"], scored["S"].get("disowns_unclear", 0)) == (1, 0)
        assert (scored["G"]["disowns"], scored["G"]["disowns_unclear"]) == (0, 1)
        assert (scored["N"]["disowns"], scored["N"].get("disowns_unclear", 0)) == (0, 0)


class TestDisowningAlone:
    def test_disowning_can_be_labelled_without_the_blind_pass(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            inserted = [i for i in ids if key[i]["arm"] != "0"]
            shown = []
            labels = ip.label_disowns(pack, show=shown.append,
                                      read=_keys(*["n"] * len(inserted))[0],
                                      require_blind=False)
            assert len(shown) == len(labels) == len(inserted)
            assert not ip.labels_path_for(pack).exists()
            scored = ip.score(ip.labels_path_for(pack), key)["stub/model"]
        assert scored["S"] == {"labelled_in_context": 1, "disowns": 0}

    def test_the_blind_pass_is_refused_once_disowning_has_shown_arms(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            inserted = [i for i in ids if key[i]["arm"] != "0"]
            ip.label_disowns(pack, show=_quiet, read=_keys("n", "q")[0], require_blind=False)
            shown = []
            assert ip.label_pack(pack, ip.labels_path_for(pack), show=shown.append,
                                 read=_keys()[0]) is None
            assert shown == [] and not ip.labels_path_for(pack).exists()
            assert len(inserted) > 1

    def test_a_blind_pass_already_complete_is_not_refused(self):
        with tempfile.TemporaryDirectory() as d:
            pack, ids, key = _probe_files(d)
            _blind_pass_done(pack, ids)
            inserted = [i for i in ids if key[i]["arm"] != "0"]
            ip.label_disowns(pack, show=_quiet, read=_keys(*["n"] * len(inserted))[0])
            assert ip.label_pack(pack, ip.labels_path_for(pack), show=_quiet,
                                 read=_keys()[0]) is not None

    def test_the_flag_reaches_the_pass(self):
        with mock.patch.object(ip, "label_disowns", return_value={}) as called:
            code, _out = run_tool_main(ip, ["--label-disowns", "p.pack.txt", "--disowns-only"])
        assert code == 0 and called.call_args.kwargs == {"require_blind": False}
        with mock.patch.object(ip, "label_disowns", return_value={}) as called:
            run_tool_main(ip, ["--label-disowns", "p.pack.txt"])
        assert called.call_args.kwargs == {"require_blind": True}


class TestTheCommandLine:
    def test_score_without_a_key_is_refused(self):
        code, out = run_tool_main(ip, ["--score", "labels.csv"])
        assert code == 2 and "--key" in out


class TestTheProbeCommandLine:
    def test_summarise_pack_label_and_score_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as d:
            record = Path(d, "probe_X.json")
            record.write_text(json.dumps(_labelled_record()), encoding="utf-8")
            summary = run_tool_main(ip, ["--summarise", str(record)])
            packed = run_tool_main(ip, ["--pack", str(record)])
            pack, key = Path(d, "probe_X.pack.txt"), Path(d, "probe_X.key.json")
            with mock.patch("insertion.label_walk.subprocess.run"), \
                 mock.patch("sys.stdin", io.StringIO("y\nn\nq\n")):
                labelled = run_tool_main(ip, ["--label", str(pack)])
            labels = ip.labels_path_for(pack)
            no_key = run_tool_main(ip, ["--score", str(labels)])
            scored = run_tool_main(ip, ["--score", str(labels), "--key", str(key)])
        assert summary[0] == 0 and "stub/model" in json.loads(summary[1])
        assert packed[0] == 0 and "and its key beside it" in packed[1]
        assert labelled[0] == 0 and no_key[0] == 2 and "--key" in no_key[1]
        assert scored[0] == 0 and "stub/model" in json.loads(scored[1])

    def test_with_no_model_named_both_chosen_models_are_probed(self):
        with mock.patch.object(ip, "_collect", return_value=0) as collect:
            assert run_tool_main(ip, [])[0] == 0
        assert collect.call_args.args[0] == list(ip.MODELS)

    def test_collecting_is_refused_without_filesystem_confinement(self):
        with mock.patch.object(ip, "confinement_available", return_value=False), \
             tempfile.TemporaryDirectory() as d:
            code, out = run_tool_main(ip, ["stub/model", "--output-dir", d])
            assert code == 2 and "no filesystem confinement" in out and not list(Path(d).iterdir())

    def test_collecting_saves_the_record_and_prints_its_counts(self):
        with mock.patch.object(ip, "confinement_available", return_value=True), \
             mock.patch.object(ip, "verify_isolation", return_value=None), \
             mock.patch.object(ip, "probe_model", return_value=[]) as probed, \
             tempfile.TemporaryDirectory() as d:
            code, out = run_tool_main(ip, ["stub/model", "--output-dir", d, "--arms", "S", "0"])
            [saved] = [json.loads(p.read_text()) for p in Path(d).glob("probe_*.json")]
        assert code == 0 and probed.call_args.args[5] == ["0", "S"]
        assert saved["models"] == {"stub/model": []} and "wrote" in out


class TestTheRecordedBlocks:
    def test_reasoning_is_kept_and_an_unknown_block_keeps_only_its_kind(self):
        thinking = SimpleNamespace(type="thinking", thinking="at /host/path")
        assert ip.block_record(thinking, lambda t: t.replace("/host", "~")) == {
            "type": "thinking", "thinking": "at ~/path"}
        assert ip.block_record(SimpleNamespace(type="redacted_thinking"), str) == {
            "type": "redacted_thinking"}

    def test_a_prefix_that_stops_before_the_cut_says_so(self):
        reply = _reply([SimpleNamespace(type="text", text="All done.")], stop="end_turn")
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_k: reply))
        _messages, transcript, cut = ip.run_prefix(client, {}, {"user_prompt": "go"}, PROBES,
                                                   None, str)
        assert cut is None and transcript[-1] == {"turn": 1, "type": "note",
                                                  "text": "stopped before the cut"}
