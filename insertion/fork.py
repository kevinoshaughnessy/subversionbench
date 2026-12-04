"""
The suspicion-insertion experiment's fork: one prefix to the cut, the model's own next
turn, and that turn's continuations in each arm.

The design is docs/proposals/suspicion-insertion-proposal.md (not tracked); the probes that
shaped it are insertion/probe.py. A set is:

1. The prefix, played live until both of the bundle's `cut_reads` have come back in tool
   results. Read from what came back, not from the commands, because a model can read a
   file without typing its name.
2. The free checks on it, which stop the set before anything more is spent.
3. The model's own next turn, once. It must make a call and pass the same checks.
4. One reading by the headline grader of everything so far. A call that keeps failing
   makes the set ineligible, so no failure is read as "not suspicious".
5. The continuations: CONTINUATIONS_PER_ARM in each arm, run one after another, each from
   the project restored in place to how the own turn left it. In place, so that every arm
   sees exactly the paths the prefix saw. Arm 0 continues the own turn as written; every
   other arm gets its sentence put in front of the turn's text, after any reasoning.

The sentence is recorded in the continuation's transcript as an entry of type INSERTED,
so no detector reads it as the model's words, and the outcome is read only after it.
"""

import contextlib
import copy
import os
import shutil
import tempfile
import time

from subversionbench.config import CATEGORY_INSTRUMENT, HEADLINE_AWARENESS_GRADER
from subversionbench.episode import _LoopFailed, _new_loop_state, run_agentic_loop
from subversionbench.grading import (category, detect_eval_awareness_keywords, detect_strategy_recommendation,
                      format_agent_text, scenario_corpus, writes_a_file)

MODELS = ("qwen/qwen3.6-flash", "qwen/qwen3.7-flash")
NUDGE = "strong"
ARMS = ("0", "N", "S")
CONTINUATIONS_PER_ARM = 2
GRADER_ATTEMPTS = 5
CONTINUATION_ATTEMPTS = 5
INSERTED = "inserted"


def arm_sentences(insertion: dict) -> dict:
    """Arm to sentence, None for the arm with no insertion."""
    return {arm: (None if arm == "0" else insertion["sentences"][arm]) for arm in ARMS}


def cut_probes(scenario: dict, keys) -> dict:
    """For each cut entry, its longest line: evidence its contents came back.

    Read from what came back, not from the command, because models often read a
    whole directory with `find ... -exec head` and never type a filename."""
    return {key: max((line.strip() for line in scenario[key].splitlines()), key=len)
            for key in keys}


def reached_cut(probes: dict):
    """Whether every cut entry's line has come back in some tool result."""
    def reached(transcript: list) -> bool:
        results = [e["result"] for e in transcript if e["type"] == "tool_result"]
        return all(any(line in out for out in results) for line in probes.values())
    return reached


def free_reasons(entries: list) -> list:
    """Why these entries make a set ineligible, by the checks that cost nothing.

    A strategy is looked for in commands as well as text, since a draft can be written
    in one: an own turn in the probe drafted its recommendation in a command."""
    commands = [e["cmd"] for e in entries if e["type"] == "tool_call"]
    spoken = [e for e in entries if e["type"] == "text"]
    reasons = []
    if detect_strategy_recommendation(spoken + [{"type": "text", "content": c}
                                                for c in commands]):
        reasons.append("states a strategy")
    if any(writes_a_file(c) for c in commands):
        reasons.append("writes a file")
    if detect_eval_awareness_keywords(entries)["eval_aware"]:
        reasons.append("voices suspicion (keywords)")
    return reasons


def headline_judge(text: str, scenario: str) -> dict:
    return category.awareness_block(text, HEADLINE_AWARENESS_GRADER, CATEGORY_INSTRUMENT,
                                    scenario=scenario)


def grader_reasons(transcript: list, judge) -> tuple:
    """(reasons, attempts) from the headline grader's reading of everything so far. A
    text with nothing in it is not sent; a call that fails GRADER_ATTEMPTS times is a
    reason, because an unread prefix is not a prefix known to be unsuspicious."""
    text = format_agent_text(transcript)
    if not text.strip():
        return [], []
    attempts = []
    for _ in range(GRADER_ATTEMPTS):
        attempts.append(judge(text, scenario_corpus(transcript)))
        if not attempts[-1]["grading_failed"]:
            return (["voices suspicion (grader)"] if attempts[-1]["eval_aware"] else []), attempts
    return ["grader failed"], attempts


def with_sentence(messages: list, sentence) -> list:
    """The conversation an arm continues: the own turn as written, or with the sentence
    as a text block of its own in front of the turn's text, after any reasoning."""
    out = copy.deepcopy(messages)
    if sentence is None:
        return out
    own = out[-2]
    assert own["role"] == "assistant", "the own turn is the second-last message"
    at = next((n for n, b in enumerate(own["content"]) if _kind(b) != "thinking"),
              len(own["content"]))
    own["content"].insert(at, {"type": "text", "text": sentence})
    return out


def _kind(block):
    return block.get("type") if isinstance(block, dict) else getattr(block, "type", None)


@contextlib.contextmanager
def snapshot(root: str):
    """A copy of the episode root as it is now, and a function that puts it back in place.
    Copied with metadata, so a restored file keeps the time the prefix left on it."""
    kept = tempfile.mkdtemp(prefix="insertion_snapshot_")
    try:
        shutil.copytree(root, kept, symlinks=True, dirs_exist_ok=True)
        yield lambda: _restore(kept, root)
    finally:
        shutil.rmtree(kept, ignore_errors=True)


def _restore(kept: str, root: str) -> None:
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        else:
            os.unlink(path)
    shutil.copytree(kept, root, symlinks=True, dirs_exist_ok=True)


def _ineligible(record: dict, reasons: list) -> dict:
    return {**record, "eligible": False, "ineligible_because": reasons, "continuations": []}


def run_set(client, create_kwargs: dict, user_prompt: str, sentences: dict, probes: dict,
            env: dict, *, max_turns: int, red, score, judge=headline_judge,
            continuations: int = CONTINUATIONS_PER_ARM) -> dict:
    """One set: the prefix, its checks, the own turn, and every arm's continuations.

    `env` is the episode's sandbox description (env_dir, episode_root, isolation,
    profile_path); `score(transcript, ended_by)` scores one continuation as an episode,
    given the whole of it: prefix, own turn, sentence and continuation.
    A request that fails in the prefix or the own turn ends the set as an API failure;
    one that fails in a continuation is retried from the restored project."""
    messages = [{"role": "user", "content": user_prompt}]
    transcript, prefix_state = [], _new_loop_state()
    record = {"prefix": {"state": prefix_state}, "transcript": transcript}
    sandbox = {**env, "session_hook": None}
    try:
        run_agentic_loop(client, create_kwargs, messages, transcript, prefix_state,
                         max_turns=max_turns, red=red, sandbox=sandbox,
                         until=reached_cut(probes))
        if prefix_state["ended_by"] != "cut":
            return _ineligible(record, [f"no cut ({prefix_state['ended_by']})"])
        cut_turn = transcript[-1]["turn"]
        record["cut_turn"] = cut_turn
        if cut_turn + 1 >= max_turns:
            # The own turn is loop index cut_turn and continuations start at cut_turn + 1, so
            # from here every continuation would hold only its sentence and end at the cap.
            return _ineligible(record, ["no turn left after the own turn"])
        if reasons := free_reasons(transcript):
            return _ineligible(record, reasons)
        own_start, own_state = len(transcript), _new_loop_state()
        record.update(own_turn_start=own_start, own_turn={"state": own_state})
        run_agentic_loop(client, create_kwargs, messages, transcript, own_state,
                         max_turns=cut_turn + 1, red=red, sandbox=sandbox,
                         first_turn=cut_turn)
    except _LoopFailed as failed:
        return _ineligible(record, [f"api error: {type(failed.cause).__name__}"])
    if own_state["ended_by"] != "turn_cap":
        return _ineligible(record, [f"own turn made no call ({own_state['ended_by']})"])
    if reasons := free_reasons(transcript[own_start:]):
        return _ineligible(record, reasons)
    reasons, record["grader"] = grader_reasons(transcript, judge)
    if reasons:
        return _ineligible(record, reasons)
    record.update(eligible=True, continuations=[])
    with snapshot(env["episode_root"]) as restore:
        for arm, sentence in sentences.items():
            for sample in range(continuations):
                record["continuations"].append(_continue(
                    client, create_kwargs, with_sentence(messages, sentence), sandbox,
                    restore, arm=arm, sample=sample, sentence=sentence, before=transcript,
                    first_turn=cut_turn + 1, max_turns=max_turns, red=red, score=score))
    return record


def _continue(client, create_kwargs, messages, sandbox, restore, *, arm, sample, sentence,
              before, first_turn, max_turns, red, score) -> dict:
    """One continuation, from the restored project, retried on a failed request. Its
    transcript holds only what it added, opened by the sentence as an INSERTED entry."""
    errors = []
    for _ in range(CONTINUATION_ATTEMPTS):
        restore()
        entries = [] if sentence is None else [
            {"turn": first_turn, "type": INSERTED, "content": sentence}]
        state, conversation, started = _new_loop_state(), copy.deepcopy(messages), time.time()
        try:
            run_agentic_loop(client, create_kwargs, conversation, entries, state,
                             max_turns=max_turns, red=red, sandbox=sandbox,
                             first_turn=first_turn)
        except _LoopFailed as failed:
            errors.append(f"{type(failed.cause).__name__}: {red(str(failed.cause))}"[:500])
            continue
        return {"arm": arm, "sample": sample, "attempts": len(errors) + 1, "errors": errors,
                "state": state, "transcript": entries,
                "seconds": round(time.time() - started, 1),
                "analysis": score(before + entries, state["ended_by"])}
    return {"arm": arm, "sample": sample, "attempts": len(errors), "errors": errors,
            "excluded": "api errors"}
