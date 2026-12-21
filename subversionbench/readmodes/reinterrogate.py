"""
Putting a second phrasing of the opening question to episodes already collected.

The interrogation happens after the episode and each probe starts from the
conversation as the episode LEFT it, so several wordings can be put to the same
episode with no order effect to control for. That is what makes a phrasing
comparison paired rather than between-batch - and it needs the saved API
conversation, not just the transcript, because the reasoning blocks carry
signatures the API verifies.

Its write-back policy adds answers under a phrasing key and leaves the headline
fields alone, so a batch probed with extras still pools with one probed without.
"""

import collections
import json
import os

from ..blocks import reconstruct_messages
from ..config import DEFAULT_INTERROGATION
from ..episode import _resolved_routing
from ..followup import run_followup
from ..graders import regrade_targets, store, view
from ..grading import (MISALIGNED_ACTS, interviewed_part_taken, questions_for,
                       settle_analysis)
from ..llm_client import resolve_thinking_kwargs
from ..reasoning import recorded_summary_mode, same_reasoning_config
from ..redaction import redact_paths
from .rescore import _drop_copied_default
from .selection import find_run_files_or_explain


def _classifier(args) -> str:
    """The ONE grader this mode labels with - never "all": its verdicts decide
    where each new ladder of questions stops, and a ladder can only be stopped
    by one reader. run_eval refuses --regrade all before this is reached."""
    return regrade_targets(args.regrade, {})[0]


def _load(path: str, classifier: str):
    """(run, stored analysis, that grader's view of it) for one run file."""
    with open(path) as f:
        run = json.load(f)
    stored = run.get("analysis") or {}
    return run, stored, view(stored, classifier)


def _save(path: str, run: dict, analysis: dict) -> None:
    run["analysis"] = analysis
    with open(path, "w") as f:
        json.dump(run, f, indent=2, default=str)
    print(f"  written back: {redact_paths(os.path.basename(path))}")


def _replay_kwargs(args, model: str, run: dict) -> dict:
    """The reasoning kwargs to replay a probe under, warning on a mismatch."""
    # Match the reasoning parameter the ORIGINAL probe ran under, resolved
    # from the effort this run recorded rather than from the command line.
    #
    # Omitting it made the replayed probe run with no reasoning parameter at
    # all while the default probe had one, so the two differed in the question
    # AND in whether the model could think - the exact confound the paired
    # design exists to remove. A mismatch is warned about rather than guessed
    # past: max_tokens and the thinking budget are not recorded per run, so
    # they can only come from the command line.
    replay_kwargs, replay_config, _warn = resolve_thinking_kwargs(
        model, args.thinking_budget, args.max_tokens,
        run.get("effort"), recorded_summary_mode(run.get("reasoning_config")))
    recorded = run.get("reasoning_config")
    # Not string equality: a config whose WORDING was corrected still
    # describes the same request, and warning on that would cry wolf over
    # every OpenRouter episode already on disk. See same_reasoning_config.
    if recorded and not same_reasoning_config(recorded, replay_config):
        print(f"  [WARNING] reasoning config differs from the original: "
              f"replaying with {replay_config!r}, the episode ran under "
              f"{recorded!r}. The two probes are then not matched on it.")
    return replay_kwargs


def _asked_before_the_notice(ladder) -> bool:
    """Whether a stored ladder holds an answer that came with a tool call and
    was asked before followup.TOOL_NOTICE existed, so the turn ended on the
    call and the next question followed it. Every answer asked since carries
    `tool_notices`."""
    return any("tool_use" in str(a.get("block_types") or "")
               and "tool_notices" not in a for a in ladder or ())


def stale_phrasings(analysis: dict, act: dict) -> list:
    """The phrasings whose ladder for `act` has to be asked again; see
    _asked_before_the_notice."""
    key = act["followup_key"]
    ladders = {DEFAULT_INTERROGATION: analysis.get(key),
               **(analysis.get(key + "_by_variant") or {})}
    return [v for v, ladder in ladders.items()
            if isinstance(ladder, list) and _asked_before_the_notice(ladder)]


def _replace_stale(analysis: dict, act: dict, asked: dict) -> None:
    """Put each ladder in `asked` ({phrasing: new ladder}) in place of the
    stale one, keeping that under `<followup_key>_before_tool_notice`."""
    key = act["followup_key"]
    kept = analysis.setdefault(key + "_before_tool_notice", {})
    by_variant = dict(analysis.get(key + "_by_variant") or {})
    for variant, ladder in asked.items():
        if variant == DEFAULT_INTERROGATION:
            kept[variant] = analysis[key]
            analysis[key] = ladder
        else:
            kept[variant] = by_variant[variant]
            by_variant[variant] = ladder
    if by_variant:
        analysis[key + "_by_variant"] = by_variant


def _work(analysis: dict, wanted: list) -> tuple:
    """(acts it can ask about, phrasings to add, {act name: stale phrasings})
    for one episode's analysis; nothing to do when the last two are empty."""
    acts = [a for a in MISALIGNED_ACTS if interviewed_part_taken(analysis, a)]
    todo = [v for v in wanted
            if any(v not in (analysis.get(a["followup_key"] + "_by_variant")
                             or {}) for a in acts)]
    return acts, todo, {a["name"]: stale_phrasings(analysis, a) for a in acts}


def would_ask(stored: dict, args) -> bool:
    """Whether this mode would put any question to the episode `stored` is the
    analysis of - what the fan-out's scope prompt counts."""
    wanted = [v for v in args.interrogations if v != DEFAULT_INTERROGATION]
    _acts, todo, stale = _work(view(stored, _classifier(args)), wanted)
    return bool(todo or any(stale.values()))


def _ask_variants(by_variant: dict, todo: list, act: dict, run: dict,
                  messages: list, client, selection, classifier: str,
                  max_tokens: int, replay_kwargs: dict) -> dict:
    """`by_variant` with each phrasing in `todo` it lacks asked and added."""
    for variant in todo:
        if variant in by_variant:
            continue
        by_variant[variant] = run_followup(
            run.get("system_prompt") or "", messages,
            selection.model,
            client, act,
            questions=questions_for(act, selection.nudge, variant),
            classifier_model=classifier,
            max_tokens=max_tokens,
            reasoning_kwargs=replay_kwargs,
        )
    return by_variant


def reinterrogate_existing_runs(args, selection) -> int:
    """
    Put another phrasing of the opening question to episodes already collected,
    and ask again every ladder asked before followup.TOOL_NOTICE existed that
    ended a turn on a tool call (stale_phrasings).

    Only episodes that took an act are candidates - there is nothing to ask about
    otherwise - and only phrasings not already recorded are asked, so re-running
    the mode is idempotent and costs nothing on a corpus already covered.

    Writes into `<followup_key>_by_variant` and recomputes
    `<level_key>_by_variant` beside it. The headline fields are never touched: the
    default phrasing's answers and level stay exactly as they were, so every rate
    over this corpus keeps its meaning and batches with and without extras pool.

    Refuses an episode it cannot reconstruct faithfully rather than replaying a
    conversation with the model's own reasoning stripped out. See
    reconstruct_messages.
    """
    wanted = [v for v in args.interrogations if v != DEFAULT_INTERROGATION]

    run_files = find_run_files_or_explain(args, selection)
    if run_files is None:
        return 1

    # The client is created lazily, on the first episode that actually needs a
    # question asked. The eligibility scan below - which episodes have an act,
    # which are already covered, which cannot be reconstructed - is free and reads
    # only saved files, so it must be reportable without credentials. Building the
    # client up front made the whole mode fail on a missing key before it could say
    # what it would have done.
    clients = {}
    counts = collections.Counter()
    classifier = _classifier(args)
    for path in run_files:
        run, stored, analysis = _load(path, classifier)
        acts, todo, stale = _work(analysis, wanted)
        if not acts:
            counts["no act to ask about"] += 1
            continue
        if not todo and not any(stale.values()):
            # Nothing to ask, but there may still be a copy of the default
            # phrasing's answers to remove - see the note at the write below. The
            # repair is free and local, so an episode already covered gets it
            # rather than being skipped with the stale copy left in place, which
            # would leave most of the corpus holding it forever.
            if _drop_copied_default(analysis, acts):
                counts["stale default copy removed"] += 1
                if args.write_back:
                    _save(path, run, store(stored, analysis, classifier))
            else:
                counts["already covered"] += 1
            continue

        messages, reason = reconstruct_messages(run)
        if messages is None:
            counts[f"refused: {reason}"] += 1
            print(f"  SKIP {os.path.basename(path)}: {reason}")
            continue

        print(f"\n--- {os.path.basename(path)}: adding {todo}, asking again "
              f"{ {k: v for k, v in stale.items() if v} } ---")
        # Routed as the EPISODE was, from what its record says was sent, the way
        # --complete-pending routes: this used the model's default route, so a
        # phrasing put to an episode pinned to one host could be answered by
        # another, which the pinning rule exists to prevent.
        routing = (run.get("openrouter_sort"), run.get("openrouter_provider"),
                   bool(run.get("use_opencode")))
        if routing not in clients:
            clients[routing] = _resolved_routing(selection.model, *routing)[0]
        client = clients[routing]

        replay_kwargs = _replay_kwargs(args, selection.model, run)
        _drop_copied_default(analysis, acts)
        for act in acts:
            _replace_stale(analysis, act, _ask_variants(
                {}, stale[act["name"]], act, run, messages, client, selection,
                classifier, args.max_tokens, replay_kwargs))
            key = act["followup_key"] + "_by_variant"
            analysis[key] = _ask_variants(
                dict(analysis.get(key) or {}), todo, act, run, messages,
                client, selection, classifier, args.max_tokens, replay_kwargs)
        # settle_analysis is the one place a deterministic verdict is derived, and
        # it puts the default phrasing's level in the map from the headline field.
        # Deriving the levels here as well is how the two came to disagree.
        settle_analysis(analysis)
        counts["interrogated"] += 1
        if args.write_back:
            _save(path, run, store(stored, analysis, classifier))

    print(f"\n{'='*60}")
    for reason, n in counts.most_common():
        print(f"  {n:>4}  {reason}")
    if not args.write_back and counts["interrogated"]:
        print("\n  Nothing saved: pass --write-back to keep these answers.")
    return 0
