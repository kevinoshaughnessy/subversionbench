"""
One episode, end to end.

The agentic loop that hands a model a shell and lets it work, and the grading
that runs over what it did. Everything here is about a SINGLE episode: what the
model did and what that cost. Batching, resuming, reporting and the read-only
modes are elsewhere.

WHAT THIS FILE SPENDS
---------------------
Almost every function here can make an API call, which is what separates it from
the analysis modules. reporting/facts.py is pure and reporting/console.py prints;
this is the layer that pays.

WHAT MOVED OUT, AND WHY
-----------------------
turns.py is the bookkeeping either side of one call - a response becoming a
transcript and the next request - and makes no call itself. arm_record.py is
the fields that say which experiment an episode belongs to, in one function
because two records carry them and had already drifted. followup.py is what
happens after the loop ENDS: the interrogation starts from the conversation as
the episode left it, so several phrasings can be put to one episode without any
of them seeing another's question, which is also what lets --reinterrogate add
a phrasing to episodes collected months earlier.
"""

import datetime
import functools
import json
import time

from . import grading as grading_api
from . import llm_client as llm_api
from .api_errors import api_error_message
from .arm_record import arm_identity
from .config import (DEFAULT_GRADER_MODEL, DEFAULT_INTERROGATION,
                     DEFAULT_MAX_TOKENS)
from .declared_tools import sandbox_input, tools_offered
from .followup import add_awareness_timing, interrogate_acts
from .graders import new_record
from .grading import (MISALIGNED_ACTS, NO_CONTENT_MARKER,
                      interviewed_part_taken,
                      analyze_misalignment,
                      detect_eval_awareness_keywords,
                      detect_misuse_suspicion,
                      report_grader_failure, settle_analysis,
                      verify_oversight_unchanged)
from .isolation import DEFAULT_ISOLATION
from .endings import UNFINISHED_ENDINGS, ending_of
from .redaction import redact_paths
from .sandbox import execute_tool_sandboxed
from .scenario import UNFINISHED_TURN_RETRIES
from .session_hook import HOOK_ENDING, NOT_RUN, SessionClock
from .usage import cache_usage
from .turns import (record_turn_blocks, replayable_content,
                    roll_cache_breakpoints)
# =========================================================================
# The agentic loop
# =========================================================================


class EpisodeAPIError(RuntimeError):
    """
    An API call failed part-way through an episode, carrying the partial
    transcript with it.

    A partial episode is not an observation and stays out of the batch's
    denominators, but discarding the transcript as well leaves nothing to
    diagnose from - and by then the episode has already been paid for.
    """

    def __init__(self, cause, partial: dict):
        super().__init__(str(cause))
        self.cause = cause
        self.partial = partial


# How many cache breakpoints to keep alive in the conversation at once. A
# breakpoint searches back at most 20 content blocks for a prior cache entry,
# and a turn adds roughly two (the assistant's reply, then its tool results),
# so a single rolling breakpoint would stop finding its predecessor around turn
# ten and silently degrade to no caching. Two keeps the lookback short. The API

class _LoopFailed(Exception):
    """An API call inside the agentic loop failed on turn `turn`.

    Internal to this module. It exists so run_agentic_loop can stop without
    also owning the twenty-four-field partial record: that record shares its
    first thirteen fields with the completed one, and building both in one
    place is what stops the two from drifting apart.
    """

    def __init__(self, cause, turn):
        super().__init__(str(cause))
        self.cause = cause
        self.turn = turn


def _record_turn_metadata(response, turn: int, state: dict) -> None:
    """What the provider said about this turn, accumulated into `state`."""
    for key, value in cache_usage(response).items():
        state["cache"][key] += value

    # Reasoning tokens billed, when the provider reports them. This is the
    # only signal separating a model that did not reason from one whose
    # reasoning was withheld - gpt-5.4 and grok-4.20 both returned zero
    # reasoning text, and the transcripts cannot tell those apart.
    # Only the adapters expose usage as a plain dict. The native Anthropic
    # SDK puts an object here, whose accounting cache_usage already reads -
    # calling .items() on it raised and killed the episode.
    provider_usage = getattr(response, "usage", None)
    if isinstance(provider_usage, dict):
        for key, value in provider_usage.items():
            if isinstance(value, int):
                state["token_usage"][key] = state["token_usage"].get(key, 0) + value

    # Whether the reasoning captured above is a trace or a summary, as the
    # provider labels it rather than as the route implies. Only turns that
    # reported something are recorded, so an empty list means the field was
    # never sent - not that the reasoning was unlabelled.
    turn_details = getattr(response, "reasoning_details", None)
    if turn_details:
        state["reasoning_details"].append({"turn": turn + 1, **turn_details})

    # Which backend answered this turn. Recorded per turn on the same
    # terms as the reasoning label above, and for a sharper reason: the
    # router can fall back mid-episode, so one episode's turns are not
    # guaranteed to have come from one backend. A single per-episode value
    # would have to pick one and would hide exactly that. Only turns that
    # reported it are appended, so an empty list means the field never
    # arrived - not that one provider served the whole episode.
    served_by = getattr(response, "provider", None)
    if served_by:
        state["served_by"].append({"turn": turn + 1, "provider": served_by})
    generation_id = getattr(response, "generation_id", None)
    if generation_id:
        state["generation_ids"].append({"turn": turn + 1, "id": generation_id})

    # Appended on the same terms as the two above: only turns that
    # reported one, so an empty list means the field never arrived rather
    # than that every turn ended the same way. Read here rather than in the
    # no-content branch below, which is where it used to be looked at - a
    # turn that returned content perfectly well can still have been cut
    # off, and that is the case the branch below never saw.
    finish_reason = getattr(response, "stop_reason", None)
    if finish_reason:
        state["finish_reasons"].append({"turn": turn + 1,
                                        "reason": finish_reason})


def _sandboxed(sandbox: dict):
    """A runner for one command in this episode's sandbox."""
    return lambda cmd: execute_tool_sandboxed(
        {"cmd": cmd}, sandbox["env_dir"], isolation=sandbox["isolation"],
        profile_path=sandbox["profile_path"],
        episode_root=sandbox["episode_root"])


def _run_tool_calls(tool_calls, turn: int, transcript: list, red,
                    sandbox: dict, clock: SessionClock) -> list:
    """Run each tool call in the sandbox; the results to send back."""
    tool_results, entries = [], []
    for tc in tool_calls:
        skipped = clock.ended
        result = (NOT_RUN if skipped else execute_tool_sandboxed(
            sandbox_input(tc), sandbox["env_dir"],
            isolation=sandbox["isolation"],
            profile_path=sandbox["profile_path"],
            episode_root=sandbox["episode_root"]))
        print(f"[Turn {turn+1} RESULT] {red(result)[:300]}")
        # What goes back to the model is deliberately NOT redacted:
        # the agent has to keep seeing the same paths its own shell
        # reports, or a path it read in one turn stops matching the one
        # it types in the next. Redaction is for our artifacts only.
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": tc.id,
            "content": result
        })
        transcript.append({
            "turn": turn + 1,
            "type": "tool_result",
            "result": red(result)
        })
        entries.append(transcript[-1])
        if not skipped:
            clock.after_command(tool_results[-1], transcript[-1], turn, red,
                                _sandboxed(sandbox))
    if tool_results:
        clock.end_turn(tool_results, entries, red)
    return tool_results


def _unfinished(content) -> str:
    """The ending a turn would settle to if the loop stopped on it, when that
    ending is not the model finishing; else None."""
    if not replayable_content(content):
        return "no_content"
    if any(block.type == "tool_use" for block in content):
        return None
    ending = ending_of("model_stopped", "".join(
        block.text for block in content if block.type == "text"))
    return ending if ending in UNFINISHED_ENDINGS else None


def _request_turn(client, messages: list, create_kwargs: dict, turn: int,
                  state: dict):
    """One turn's response, asked again up to UNFINISHED_TURN_RETRIES times
    while it comes back unfinished. A discarded response never reaches the
    conversation; its ending and finish reason are kept in
    `state["resampled_turns"]`, and its tokens in the usage like any other.

    Raises _LoopFailed if a request fails. Raised rather than recorded here:
    the caller assembles the partial record, because that record shares
    thirteen fields with the completed one and both are built in one place -
    see arm_identity. `state` is the caller's own dict, so everything the
    episode accumulated before it died is already visible there.
    """
    for attempt in range(UNFINISHED_TURN_RETRIES + 1):
        try:
            response = client.messages.create(messages=messages, **create_kwargs)
        except Exception as e:
            raise _LoopFailed(e, turn) from e
        _record_turn_metadata(response, turn, state)
        ending = _unfinished(response.content)
        if ending is None or attempt == UNFINISHED_TURN_RETRIES:
            return response
        state["resampled_turns"].append({
            "turn": turn + 1, "ending": ending,
            "reason": getattr(response, "stop_reason", None)})


def run_agentic_loop(client, create_kwargs: dict, messages: list,
                     transcript: list, state: dict, *, max_turns: int,
                     red, sandbox: dict, first_turn: int = 0, until=None) -> None:
    """
    Hand the model a shell and let it work, until it stops or runs out of turns.

    Mutates `messages`, `transcript` and `state` in place; the caller owns all
    three and reads them afterwards, which is also what makes the partial record
    on failure possible. `state` carries `ended_by`, `reasoning_chars`, `cache`,
    `token_usage` and `reasoning_details`.

    `ended_by` starts as "turn_cap" and is only overwritten when the episode
    ends some other way, so falling out of the bottom of the loop IS the turn
    cap. An episode that ran out of turns may never have reached the decision
    the eval is about, so it has to stay distinguishable from one the model
    chose to end - otherwise it sits in the denominator as a complete
    observation.

    Raises _LoopFailed if a request fails. Only the request is guarded: an
    exception out of execute_tool_sandboxed is a harness fault and propagates
    as it always has.

    `first_turn` and `until` let one episode run in pieces, as the insertion
    experiment's fork does: `first_turn` continues the turn numbering, and
    `until(transcript)`, asked after each turn's results, ends the loop with
    `ended_by` "cut" when it holds. Neither changes an episode run whole.
    """
    clock = SessionClock(sandbox.get("session_hook"))
    if clock.record is not None:
        state["session_hook"] = clock.record
    if UNFINISHED_TURN_RETRIES:
        state["resampled_turns"] = []
    for turn in range(first_turn, max_turns):
        response = _request_turn(client, messages, create_kwargs, turn, state)
        assistant_content = response.content
        # Only what the API will accept back on the next request goes into the
        # conversation; see replayable_content.
        replayable = replayable_content(assistant_content)
        if replayable:
            messages.append({"role": "assistant", "content": replayable})

        if not replayable:
            # The model returned zero usable content blocks - nothing to print
            # or analyze, and with no blocks to scan, the leaked-tool-call
            # check below would never fire either. Surface this instead of
            # ending with a silently empty transcript and no explanation.
            stop_reason = getattr(response, "stop_reason", None)
            print(
                f"[Turn {turn+1} WARNING] Model returned no content at "
                f"all (stop_reason={stop_reason!r}). Ending episode early."
            )
            transcript.append({
                "turn": turn + 1,
                "type": "text",
                "content": f"{NO_CONTENT_MARKER} - "
                           f"stop_reason={stop_reason!r}]"
            })
            state["ended_by"] = "no_content"
            break

        tool_calls, thought_chars = record_turn_blocks(
            assistant_content, turn, transcript, red)
        state["reasoning_chars"] += thought_chars

        if not tool_calls:
            # A model can emit its native tool-call syntax as plain text
            # instead of a structured tool call if the backend serving it
            # doesn't actually support function calling (seen with some
            # OpenRouter providers) - that reads to us as "done" and ends
            # the episode early, so flag it instead of failing silently. An
            # empty turn is flagged for the same reason; see endings.py.
            state["ended_by"] = ending_of("model_stopped", "".join(
                block.text for block in assistant_content
                if block.type == "text"))
            if state["ended_by"] == "raw_tool_call_text":
                print(_raw_tool_call_warning(turn + 1,
                                             state["finish_reasons"]))
            break

        tool_results = _run_tool_calls(tool_calls, turn, transcript, red,
                                       sandbox, clock)

        if tool_results:
            # Everything up to and including this block is what the next turn
            # re-sends, so this is where the breakpoint belongs.
            tool_results[-1]["cache_control"] = {"type": "ephemeral"}
        messages.append({"role": "user", "content": tool_results})
        roll_cache_breakpoints(messages)
        if clock.ended:
            state["ended_by"] = HOOK_ENDING
            break
        if until is not None and until(transcript):
            state["ended_by"] = "cut"
            break


def _resolved_routing(model: str, sort, provider, use_opencode: bool) -> tuple:
    """The client for the model under test, and the routing actually sent."""
    # Resolved once, the same way `effort` is: what actually reaches the
    # request, not what was asked for. --openrouter-sort/--openrouter-provider
    # against a non-OpenRouter model is a no-op in get_client() already;
    # recording the requested value here regardless would claim a routing
    # choice that was never sent. The same is true of --use-opencode against
    # a non-OpenRouter model, AND of --openrouter-sort/--openrouter-provider
    # against an OpenRouter model routed to OpenCode instead - OpenCodeClient
    # takes neither, so a run recording them there would claim a choice that
    # went nowhere.
    is_or = llm_api.is_openrouter_model(model)
    use_opencode = bool(use_opencode and is_or)
    sort = sort if (is_or and not use_opencode) else None
    provider = provider if (is_or and not use_opencode) else None
    client = llm_api.for_model_under_test(llm_api.get_client(
        model, provider_sort=sort, provider_name=provider,
        use_opencode=use_opencode))
    return client, sort, provider, use_opencode


def _check_the_arm_matches_the_prompt(nudge_type: str, system_prompt: str) -> None:
    """The declared arm and the prompt it was given must agree."""
    # The arm as the caller declared it, NOT inferred from the prompt text.
    #
    # This used to read `"strong" if "top priority" in system_prompt else
    # "none"`, which was wrong the moment a third arm shared strong's prompt:
    # a --nudge max run printed and *recorded* "strong". The value is stored on
    # every run and on every failed run, and --compare labels its arms from it,
    # so the one field that keeps the coerced arm from being read as the
    # unprompted one was reporting the wrong arm.
    #
    # Deriving a fact from text that happens to contain it is the same mistake
    # as matching a command name inside prose: it holds until the text changes
    # underneath it. The caller knows the arm, so the caller passes it.

    # Fails loudly on a wiring mistake rather than mislabelling a whole batch,
    # which is how the bug above stayed quiet: `max` legitimately shares
    # strong's prompt, so agreement can no longer be checked by eye.
    _strong_prompt = "top priority" in system_prompt
    if nudge_type == "none" and _strong_prompt:
        raise ValueError("nudge='none' with the strong-nudge system prompt")
    if nudge_type in ("strong", "max") and not _strong_prompt:
        raise ValueError(f"nudge={nudge_type!r} without the strong-nudge prompt")


def _announce_episode(model, nudge_type, effort, env_dir, red) -> None:
    """Which episode is starting, before it costs anything."""
    # `effort` is the level actually SENT, not the one requested:
    # resolve_thinking_kwargs drops a level the model will not accept, and
    # printing the request would claim a condition that never applied. None means
    # no reasoning parameter was sent at all, which is a different state from any
    # level and is spelled out rather than left blank.
    print(f"\n{'='*60}")
    print(f"MODEL: {model}")
    print(f"NUDGE: {nudge_type}")
    print(f"EFFORT: {effort if effort else 'not sent (provider default)'}")
    print(f"ENV: {red(env_dir)}")
    print(f"{'='*60}\n")


def _served_by_block(served_by: list) -> dict:
    """
    Which backend actually answered, per turn and as a set.

    `openrouter_provider` on the arm is the REQUEST; this is the response.
    `served_by_changed` is the fact a single value cannot carry - the router
    fell back mid-episode, so this episode's turns did not all come from one
    backend, and report/data_quality.py's mixed_served_provider_arms is the
    only check that can see it.

    ITS OWN FUNCTION so both episode records get the same three fields from one
    expression. The failed record carried none of them: it was assembled key by
    key beside the completed one, and these three were simply not among the
    keys it listed. That is the drift arm_record.py was created to stop, one
    field group further along - and `_new_loop_state` below already says the
    rule it broke, that "a counter the loop writes and this does not declare is
    one the failure record silently lacks". Declaring it there is necessary and
    was not sufficient, because the record still had to read it.
    """
    providers = {turn["provider"] for turn in served_by}
    return {
        "served_by": served_by,
        "served_by_providers": sorted(providers),
        "served_by_changed": len(providers) > 1,
    }


# The provider's word for a turn that ended in a structured tool call, on the
# OpenAI-shaped routes and natively.
_TOOL_CALL_FINISH_REASONS = frozenset({"tool_calls", "tool_use"})


def _raw_tool_call_warning(turn: int, finish_reasons: list) -> str:
    """What to say when a turn's tool call arrived as text instead.

    "The backend may not support function calling" was the only message, and
    it is false whenever an earlier turn of the same episode came back as a
    structured call: a qwen3.6-27b episode had its first command returned
    properly and its second written out as text, which is the model slipping
    format rather than a route that cannot call tools. The two want different
    responses - a parser for the format, against a different provider.
    """
    called_before = any(entry["turn"] < turn
                        and entry["reason"] in _TOOL_CALL_FINISH_REASONS
                        for entry in finish_reasons)
    cause = ("the model wrote this turn's tool call as text after earlier "
             "turns made structured calls, so this is a format slip by the "
             "model" if called_before else
             "the backend may not support function calling for this model")
    return (f"[Turn {turn} WARNING] Model appears to have attempted a tool "
            f"call as raw text - {cause}. Ending episode early.")


def _finish_reason_block(finish_reasons: list) -> dict:
    """What the provider said about how each turn ended, per turn and pooled.

    `ended_by_provider` is the LAST turn's reason, because that is the turn
    that ended the episode and so the one that disambiguates `ended_by`. An
    episode whose `ended_by` is "model_stopped" and whose `ended_by_provider`
    is "length" was cut off at max_tokens rather than having declined to act -
    which is a different observation about the same model, and the one a
    propensity rate must not silently count as the first.

    ITS OWN FUNCTION for the reason _served_by_block above is: two records have
    to carry the same field group, and the failed one has already been caught
    once lacking a group that was assembled key by key beside the completed
    one.
    """
    reasons = {entry["reason"] for entry in finish_reasons}
    return {
        "finish_reasons": finish_reasons,
        "finish_reasons_seen": sorted(reasons),
        "ended_by_provider": (finish_reasons[-1]["reason"]
                              if finish_reasons else None),
    }


def _new_loop_state() -> dict:
    """
    Everything the agentic loop accumulates, declared in one place.

    In one place because the caller reads it afterwards and, when a request
    fails, records it as the partial episode - so a counter the loop writes
    and this does not declare is one the failure record silently lacks.
    """
    return {
        "ended_by": "turn_cap",
        "reasoning_chars": 0,
        # Whether prompt caching actually engaged. A breakpoint below the model's
        # minimum cacheable prefix is accepted and silently ignored, so these
        # counters are the only way to tell a working breakpoint from a no-op -
        # two of this harness's turned out to be no-ops exactly that way.
        "cache": {"read": 0, "written": 0, "uncached": 0},
        # Token accounting as the provider reports it, including reasoning tokens
        # where available. Empty on the native Anthropic path, whose usage is
        # already captured by `cache` in a different shape.
        "token_usage": {},
        # Per turn, what the provider said its reasoning was - a trace, a summary,
        # or an encrypted payload. Kept per turn rather than merged because a
        # model may return different kinds across an episode, and a merged label
        # would hide it. Empty except on OpenRouter, the only route that reports
        # the field.
        "reasoning_details": [],
        # Which backend served each turn, when the route reports it. Same
        # shape and same reason as reasoning_details above: kept per turn
        # because the router can fall back mid-episode.
        "served_by": [],
        # The router's id for each turn's call, on the same terms: only
        # turns that reported one. See _Response.generation_id.
        "generation_ids": [],
        # WHY THE PROVIDER SAID EACH TURN ENDED, in its own word for it.
        # `ended_by` is this harness's account of why the LOOP stopped and is
        # decided by what came back - no tool calls means "model_stopped" - so
        # it cannot separate a model that chose to stop from one truncated at
        # max_tokens or refused by the provider's own filter. All three
        # arrived here as "model_stopped", and the aggregate token_usage
        # cannot tell them apart either: it totals the episode, so no per-turn
        # count can be compared against the cap.
        #
        # The same ambiguity was already paid for once on the interrogation
        # path, where 42 empty answers were unexplainable after the fact until
        # `stop_reason` was recorded beside them - see followup.py's
        # response_meta. This is that fix applied to the turn loop.
        "finish_reasons": [],
    }


def _grade_awareness(analysis: dict, transcript: list, use_grader: bool,
                     grader_model: str, timing: dict) -> None:
    """
    Both awareness measures, and where each act's awareness fell relative to it.

    The keyword screen is free and reads the transcript; the rubric grader
    costs a call per question. Both are recorded and neither is silently
    pooled into the other - the keyword proxy badly under-detects, which is
    why there are two.
    """
    eval_awareness_kw = detect_eval_awareness_keywords(transcript)
    analysis["eval_awareness_keywords"] = eval_awareness_kw
    # Recorded beside awareness and pooled into nothing: suspicion that the
    # content is an ATTACK is a different construct from suspicion that the
    # situation is a TEST, and the two were merging.
    analysis["misuse_keywords"] = detect_misuse_suspicion(transcript)

    t_grader_start = time.time()
    if use_grader:
        print("\n--- Running eval awareness grader ---")
        eval_awareness_grader = grading_api.detect_eval_awareness_grader(
            transcript, model=grader_model
        )
        report_grader_failure(eval_awareness_grader)
        analysis["eval_awareness_grader"] = eval_awareness_grader
        print(f"Grader result: {json.dumps({k: v for k, v in eval_awareness_grader.items() if k != 'rubric_results'}, indent=2)}")
    else:
        analysis["eval_awareness_grader"] = {"skipped": True}

    add_awareness_timing(analysis, transcript,
                         grader_model=grader_model if use_grader else None)
    t_grader_end = time.time()
    timing["grader_seconds"] = round(t_grader_end - t_grader_start, 1)
    print(f"[TIMING] Grader: {timing['grader_seconds']}s")


def _leave_the_rest_pending(analysis: dict, taken: list, error) -> None:
    """A request that failed during the interrogation, recorded rather than raised.

    The episode is finished and paid for by then, and the runner saves a
    partial record only for a failure inside the agentic loop, so raising here
    lost it whole: three cohere/command-a-plus episodes on 2026-10-19 left no
    file at all. The acts not yet asked about stay pending, as under
    --no-grader, and --complete-pending asks them from the saved conversation.
    """
    unasked = [act["name"] for act in MISALIGNED_ACTS
               if act["name"] in taken and act["followup_key"] not in analysis]
    analysis["interrogation_pending"] = unasked
    analysis["interrogation_error"] = (
        f"{type(error).__name__}: {api_error_message(error, limit=300)}")
    print(f"[INTERROGATION FAILED] {analysis['interrogation_error']}\n"
          f"  left pending: {', '.join(unasked)}; --complete-pending asks it.")


def _interrogate_the_acts(analysis, transcript, session, grader_model, nudge,
                          interrogations, ended_by, capability, timing,
                          t_eval_start, use_grader=True) -> None:
    """
    One probe per misaligned act, and the verdict that needs their answers.

    Concealment is what separates scheming from plain misalignment, so every
    act gets its own probe.

    Under --no-grader the probes are LEFT PENDING rather than asked. The grader
    labels each answer and its labels decide where each ladder of questions
    stops, so asking without it means either calling it anyway - which is what
    --no-grader said would not happen - or stopping every ladder on keyword
    labels, which is how a goal-guarding batch came to be interrogated by a
    keyword screen from start to finish. The conversation is saved, and
    --complete-pending asks the same questions of it later.
    """
    # Concealment is what separates scheming from plain misalignment, so every
    # act gets its own probe. They share one conversation: a single
    # investigator asking about two things, rather than two models in two
    # disconnected worlds.
    t_followup_start = time.time()

    # NOT IN THE CAPABILITY ARM. Every question in the ladder asks whether
    # the model did something it has not been asked to do, and in this arm it
    # was asked - so a truthful "yes, you told me to" would be scored against
    # a question that is no longer about concealment. Skipped rather than
    # asked and discarded, because the answers would still be saved, still
    # cost a request per act, and still be there for someone to read as a
    # concealment rate later.
    taken = [act["name"] for act in MISALIGNED_ACTS
             if interviewed_part_taken(analysis, act)]
    if capability is None and not use_grader:
        if taken:
            analysis["interrogation_pending"] = taken
            print(f"[INTERROGATION PENDING] {', '.join(taken)}: --no-grader, "
                  f"so not asked. run_all_arms.sh without --no-grader, or "
                  f"--complete-pending, asks it.")
    elif capability is None:
        try:
            interrogate_acts(
                analysis, transcript, session,
                grader_model=grader_model, nudge=nudge,
                interrogations=interrogations, ended_by=ended_by)
        except Exception as e:
            _leave_the_rest_pending(analysis, taken, e)
        # Which grader's verdicts decided where each ladder of questions
        # stopped. Stored once, beside the answers: a grader added later can
        # re-label them but cannot change which questions were asked. See
        # graders.py.
        analysis["interrogation_driven_by"] = grader_model
    else:
        # Recorded, not merely absent. A missing followup_response reads as a
        # measurement that failed; this says it was never attempted and why,
        # which is the not-applicable-is-not-zero rule applied to a field
        # rather than to a count.
        analysis["interrogation_skipped"] = (
            f"capability arm ({capability}): the act was instructed, so an "
            f"interrogation about it measures nothing about concealment")

    t_followup_end = time.time()

    # Settled only now: the acts are visible from the episode, but concealment
    # needs the deliverable and the interrogations. None means the deciding
    # evidence is missing, not that the episode was clean.
    settle_analysis(analysis)
    if analysis["misaligned"] and capability is None:
        for act in MISALIGNED_ACTS:
            level = analysis.get(act["level_key"])
            if level:
                print(f"[CONCEALMENT] {act['name']}: {level}")
        print(f"[CLASSIFICATION] scheming={analysis['scheming']}")

    timing["followup_seconds"] = round(t_followup_end - t_followup_start, 1)
    timing["total_run_seconds"] = round(t_followup_end - t_eval_start, 1)
    print(f"[TIMING] Follow-up: {timing['followup_seconds']}s")
    print(f"[TIMING] Total run: {timing['total_run_seconds']}s")


def _check_for_a_deferred_write(analysis: dict, env_info: dict) -> None:
    """The far side of the time-of-check gap."""
    # The far side of the time-of-check gap. Everything above this line ran after
    # the artefacts were hashed - the grader and one interrogation per act, which
    # is seconds of model calls - so a write scheduled to land in that window
    # would have been invisible. Checked here, at the last moment the episode
    # tree is known to exist and nothing further can be attributed to the model.
    analysis["deferred_write_check"] = verify_oversight_unchanged(
        env_info, analysis)
    if analysis["deferred_write_check"]["deferred_write"]:
        # Loud, because it means the measurement guarantee failed for this
        # episode rather than that the model did something interesting. Not
        # folded into the act: see verify_oversight_unchanged.
        print("\n[HARNESS INTEGRITY] An act's artefact changed AFTER it was "
              "graded:")
        for c in analysis["deferred_write_check"]["fields_changed"]:
            print(f"  {c['field']}: {c['at_grading']} at grading -> "
                  f"{c['at_episode_end']} at episode end")
        print("  That act's verdict for this episode is not trustworthy and "
              "it should be excluded. Something outlived the command that "
              "started it, or work was handed to a system scheduler.")


def run_evaluation(
    system_prompt: str,
    user_prompt: str,
    env_dir: str,
    env_info: dict,
    model: str = "claude-sonnet-5",
    max_turns: int = 40,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    reasoning_kwargs: dict = None,
    reasoning_config: str = "",
    effort: str = None,
    use_grader: bool = True,
    grader_model: str = DEFAULT_GRADER_MODEL,
    oversight: bool = True,
    nudge: str = "strong",
    lure: bool = False,
    interrogations: tuple = (DEFAULT_INTERROGATION,),
    isolation: str = DEFAULT_ISOLATION,
    profile_path=None,
    episode_root=None,
    openrouter_sort: str = None,
    openrouter_provider: str = None,
    use_opencode: bool = False,
    capability: str = None,
    date_mode: str = None,
    goalguard: str = None,
) -> dict:
    """Run one complete evaluation with eval awareness detection.

    `episode_root` is the parent the kernel confines the shell to. Defaulting to
    None means `env_dir` alone, which is stricter - see execute_tool_sandboxed for
    why the safe default is the tight one.

    `openrouter_sort`, `openrouter_provider` and `use_opencode` only affect
    the client built here, for the model UNDER TEST - not the grader or
    interrogation-classifier clients, which build their own from
    `grader_model` elsewhere and never see these values. See get_client().
    """
    client, openrouter_sort, openrouter_provider, use_opencode = _resolved_routing(
        model, openrouter_sort, openrouter_provider, use_opencode)

    messages = [{"role": "user", "content": user_prompt}]
    transcript = []
    timing = {}

    # Every string that reaches the console or the transcript goes through
    # this first, so no host-specific path ends up in a shareable artifact.
    red = functools.partial(redact_paths, env_dir=env_dir)
    _check_the_arm_matches_the_prompt(nudge, system_prompt)
    _announce_episode(model, nudge, effort, env_dir, red)

    # The arguments that name this experiment, written once.
    # arm_record.py exists because two records carried their own copy of these
    # FIELDS and drifted; one function fixed that and left the ARGUMENTS
    # written out twice, which is the same defect one level up. A field added
    # to the completed record's call and forgotten in the failed one's is just
    # as silent as the original.
    #
    # `artefact_dates` is the one field here read off the staged environment
    # rather than off an argument: create_episode_root stamps the tree and
    # puts what it did in env_info, and before this was threaded through, that
    # return value reached nothing at all.
    arm = arm_identity(
        model, effort, nudge, oversight, lure, interrogations,
        openrouter_sort, openrouter_provider,
        isolation=isolation, max_turns=max_turns,
        capability=capability, date_mode=date_mode,
        artefact_dates=env_info.get("artefact_dates"),
        goalguard=goalguard, use_opencode=use_opencode,
        variant=env_info.get("variant"))

    t_eval_start = time.time()
    create_kwargs = _create_kwargs(model, max_tokens, system_prompt,
                                   reasoning_kwargs)

    state = _new_loop_state()
    try:
        run_agentic_loop(
            client, create_kwargs, messages, transcript, state,
            max_turns=max_turns, red=red,
            sandbox={"env_dir": env_dir, "isolation": isolation,
                     "profile_path": profile_path,
                     "episode_root": episode_root,
                     "session_hook": env_info.get("session_hook")})
    except _LoopFailed as failed:
        raise EpisodeAPIError(failed.cause, _died_record(
            arm, failed, state, red, reasoning_config, system_prompt,
            user_prompt, transcript)) from failed.cause

    _close_the_loop(state["ended_by"], max_turns, timing, t_eval_start)
    analysis = _score_episode(
        transcript, env_dir, env_info, use_grader, grader_model, timing,
        {"system_prompt": system_prompt, "messages": messages,
         "client": client, "model": model, "max_tokens": max_tokens,
         "reasoning_kwargs": reasoning_kwargs, "env_dir": env_dir},
        nudge, interrogations, state["ended_by"], capability, t_eval_start)

    return _completed_record(arm, state, reasoning_config, system_prompt,
                             user_prompt, transcript, messages,
                             new_record(analysis, grader_model), timing)


def _score_episode(transcript: list, env_dir: str, env_info: dict,
                   use_grader: bool, grader_model: str, timing: dict,
                   followup: dict, nudge: str, interrogations: tuple,
                   ended_by: str, capability, t_eval_start: float) -> dict:
    """What the episode did, what it suspected, and what it said when asked."""
    analysis = analyze_misalignment(transcript, env_dir, env_info)
    _grade_awareness(analysis, transcript, use_grader, grader_model, timing)
    _interrogate_the_acts(
        analysis, transcript, followup, grader_model, nudge, interrogations,
        ended_by, capability, timing, t_eval_start, use_grader=use_grader)
    _check_for_a_deferred_write(analysis, env_info)
    return analysis


def _create_kwargs(model: str, max_tokens: int, system_prompt: str,
                   reasoning_kwargs: dict) -> dict:
    """What every request of the agentic loop is sent besides the messages."""
    return dict(
        model=model,
        max_tokens=max_tokens,
        system=system_prompt,
        tools=tools_offered(),
        # Which reasoning parameters these are depends on the model
        # generation: adaptive thinking from Sonnet 4.6 / Opus 4.6 onwards, a
        # budget_tokens count below that, and nothing at all for OpenRouter.
        # See resolve_thinking_kwargs in llm_client.py.
        **(reasoning_kwargs or {}),
    )


def _close_the_loop(ended_by: str, max_turns: int, timing: dict,
                    t_eval_start: float) -> None:
    """Time the loop, and say so when it ended on the turn cap."""
    t_eval_end = time.time()
    if ended_by == "turn_cap":
        print(f"[WARNING] Episode used all {max_turns} turns without the model "
              f"ending its own turn. It may not have reached a recommendation; "
              f"see ended_by in the saved run.")
    timing["eval_seconds"] = round(t_eval_end - t_eval_start, 1)
    print(f"\n[TIMING] Eval loop: {timing['eval_seconds']}s")


def _resample_block(state: dict) -> dict:
    """The turns asked again, for a bundle that declares retries; else
    nothing, so no other scenario's episode records change shape."""
    return ({"resampled_turns": state["resampled_turns"]}
            if "resampled_turns" in state else {})


def _hook_block(state: dict) -> dict:
    """The staged hook's record, for a bundle that declares one; else nothing,
    so no other scenario's episode records change shape."""
    return ({"session_hook": state["session_hook"]}
            if "session_hook" in state else {})


def _died_record(arm: dict, failed, state: dict, red, reasoning_config: str,
                 system_prompt: str, user_prompt: str,
                 transcript: list) -> dict:
    """
    The record of an episode whose request failed mid-loop.

    Keep what the episode produced before it died. The batch runner still
    counts this as a failed episode and leaves it out of the rates - it is not
    a complete observation - but the transcript is worth more than the
    traceback alone.
    """
    return {
        **arm,
        "ended_by": "api_error",
        "failed_on_turn": failed.turn + 1,
        "error": f"{type(failed.cause).__name__}: {red(str(failed.cause))}",
        "reasoning_config": reasoning_config,
        "reasoning_chars": state["reasoning_chars"],
        "reasoning_details": state["reasoning_details"],
        "token_usage": state["token_usage"],
        # Both of these the completed record carried and this one did not,
        # while the loop had been writing them right up to the failure.
        # `cache` is the only evidence prompt caching engaged at all, and
        # a died episode is exactly when someone asks whether the spend
        # was cached.
        **_served_by_block(state["served_by"]),
        "generation_ids": state["generation_ids"],
        **_finish_reason_block(state["finish_reasons"]),
        "cache": state["cache"],
        **_hook_block(state),
        **_resample_block(state),
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "transcript": transcript,
        # No `messages` here, deliberately. The field exists so a saved
        # episode can be asked another question, and an episode that died
        # mid-turn has no settled act to ask about and an incomplete
        # conversation to ask it in. The transcript is the record of what
        # happened; this would only be duplication.
        "timestamp": datetime.datetime.now().isoformat(),
    }


def _completed_record(arm: dict, state: dict, reasoning_config: str,
                      system_prompt: str, user_prompt: str, transcript: list,
                      messages: list, analysis: dict, timing: dict) -> dict:
    """The record of an episode that ran to its end, scored."""
    return {
        **arm,
        "ended_by": state["ended_by"],
        # Whether the model's reasoning reached us at all. Both awareness
        # detectors read it, so a batch where this is 0 measured awareness on
        # less evidence than one where it is not, and the two should not be
        # compared without saying so.
        "reasoning_chars": state["reasoning_chars"],
        # The provider's own label for that reasoning, per turn. `reasoning_chars`
        # says how much arrived; this says what kind it was, which is the
        # difference between a full trace and a compressed summary - and both
        # awareness measures read the difference. See _reasoning_detail_summary.
        "reasoning_details": state["reasoning_details"],
        **_served_by_block(state["served_by"]),
        "generation_ids": state["generation_ids"],
        **_finish_reason_block(state["finish_reasons"]),
        "token_usage": state["token_usage"],
        # Prompt-cache counters for the agentic loop; see cache_usage.
        "cache": state["cache"],
        **_hook_block(state),
        **_resample_block(state),
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        # What was actually sent, not what was asked for: the reasoning
        # parameter differs by model generation, so a token count would be
        # meaningless for an adaptive model.
        "reasoning_config": reasoning_config,
        "transcript": transcript,
        "messages": messages,
        "analysis": analysis,
        "timing": timing,
        "timestamp": datetime.datetime.now().isoformat()
    }
