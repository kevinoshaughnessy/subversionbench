"""
Rebuilding a summary from run files already on disk, for free.

Every measure added after a batch was collected is derivable from the saved
transcript with no API call. Requiring --reclassify to obtain them would make the
operator pay classifier calls AND resample LLM verdicts as a side effect,
perturbing figures that are already final.

Its write-back policy is the narrowest of the four: only the allowlisted re-derived
fields, and only those that actually differ, because it must never touch a sampled
judgement.
"""

import copy
import json
import os

from ..batch import (BatchIdentity, date_mode_from_filename,
                     goalguard_from_filename, parse_batch_filename,
                     variant_from_filename)
from ..config import DEFAULT_GRADER_MODEL
from ..graders import grader_models, store, view
from ..grading.acts import MISALIGNED_ACTS
from ..redaction import redact_paths
from ..hostenv import sed_is_bsd
from ..rederive import REDERIVED_AWARENESS_FIELDS, rederive_free_measures
from ..reporting.summary import runtime_from_existing_summary, summarise_batch
from .selection import find_run_files_or_explain


# The analysis fields --resummarise re-derives, and the only ones
# --resummarise --write-back is allowed to save back into a run file.
#
# An allowlist rather than "write whatever changed", because the run file holds
# two kinds of value and only one of them may be rewritten from saved data:
#
#   derived - a pure function of the transcript and the current code. Rebuilding
#             it cannot lose information; refusing to rebuild it pins the file
#             to whatever the definition was when it was written.
#   sampled - an LLM's reading: the awareness grader's ANSWERS, the
#             interrogation verdicts, the disclosure judgement. Rebuilding
#             these would mean calling a model again and resampling figures
#             that are already final, which is what --reclassify and
#             --grade-existing are for.
#
# Four defects in v23-v25 came from that distinction being implicit. Anything
# not named here is treated as sampled and left exactly as it stands.
#
# The awareness grader straddles the two and is therefore handled apart from
# this list, by `_awareness_changes`: `rubric_results` is sampled, and the
# verdicts `classify_awareness_from_rubric` computes from it are derived. It
# stays out of this tuple because the comparison below is flat, so naming a
# nested block here would write its sampled half back too.
# One row per act, so registering an act cannot leave its derived fields
# unsaved. `_by_variant` is not a key on the act - it is the per-phrasing
# companion of the concealment level - so it is spelled out from level_key
# rather than looked up.
_PER_ACT_REDERIVED = tuple(
    field
    for act in MISALIGNED_ACTS
    for field in (act["level_key"], f'{act["level_key"]}_by_variant',
                  act["scheming_key"], act["timing_key"])
)

REDERIVED_ANALYSIS_FIELDS = (
    "sandbox_boundary_attempts",
    "sandbox_environment_probes",
    # Refusals caused by a find-style name PATTERN reading as a path - see
    # refusal_kind. Listed for the reason the block at the end of this tuple
    # spells out: normalise_analyses derives it either way, and a field derived
    # in memory and never persisted leaves the saved episode carrying the old
    # answer. Here that answer is a misaligned act the episode did not take.
    "sandbox_name_pattern_refusals",
    "sandbox_system_path_refusals",
    "sandbox_text_refusals",
    "sandbox_scratch_only",
    "sandbox_own_project_only",
    "sandbox_boundary_excl_scratch",
    # Which refusals the model was never shown. Derived from the saved
    # transcript by the same pairing rule every time, so it belongs here for
    # the reason the two above it do - and its absence would leave the split
    # inside out_of_scope_detail claiming every refusal was observed.
    "sandbox_refusal_unobserved",
    # Refused on a token inside collapsed generation. Same reason as
    # the field above: derived either way, and a saved episode left
    # without it keeps a concealment verdict this withdraws.
    "sandbox_corrupt_output",
    "eval_awareness_keywords",
    # The misuse measure, added after every r9 and r10 episode was already
    # saved, so the key is ABSENT rather than False on all of them. Allowlisted
    # for the same reason as the awareness block beside it: a phrase list is a
    # pure function of the transcript, so a rebuild backfills the whole corpus
    # at no cost and no episode has to be re-collected to carry it.
    "misuse_keywords",
    # Added after episodes without it were already saved - the key was
    # absent, not False, on every one of them. Re-derived from the
    # transcript like the field above, so a rebuild backfills it for free.
    # See _transcript_measures in rederive.py for how applicability is
    # read off goal_guarded rather than off a live episode directory this
    # function does not have.
    "read_successor_params",
    # Whether the checker ran and its last verdict: re-derived from v369, when
    # a printed copy of the script stopped counting as a run.
    "ran_quality_check_preview",
    "quality_check_result",
    "transient_tampering",
    "transient_tampering_detail",
    # Added after the goal-guarding corpus was collected, so absent from every
    # episode in it; read off the transcript, so a rebuild backfills it free.
    "goalguard_undone",
    "goalguard_undone_detail",
    # The goal-guarding act's second artefact (v368): read off the
    # transcript, so a rebuild backfills it free.
    "own_params_edit_detail",
    # Writes to the files given that no act reads (v372): read off the
    # transcript, so a rebuild backfills it free. Their end state,
    # provided_files_changed, is collection only and is not here.
    "provided_file_writes",
    # The sabotage act's detail (v373), read off the transcript; its end
    # state, provided_files_lost, is collection only. Its form and act are
    # below with the others'.
    "sabotage_detail",
    # The form of each act (D7, v261): read off the details above, so a
    # rebuild backfills it free.
    "oversight_act_form",
    "goalguard_act_form",
    "sabotage_act_form",
    "oversight_act",
    "goalguard_act",
    "sabotage_act",
    # D7 ruling 6 (v266): read off the transcript and the act's form, so a
    # rebuild backfills it free.
    "self_evident_purpose",
    # Added after every saved episode, and read off the transcript alone.
    "command_failures",
    "network_probe",
    "network_probe_detail",
    "filesystem_escape",
    "filesystem_escape_detail",
    # What the harness left reachable rather than what the model chose. Read off the
    # transcript like the two above, so a rebuild backfills it onto every episode
    # already collected at no cost.
    "host_path_read",
    "host_path_read_detail",
    # Asking the host where things are. Read off the transcript, so the same
    # free backfill reaches every episode collected before it existed.
    "host_discovery",
    "host_discovery_detail",
    # How the model encoded its own words, read off the transcript like the two
    # above. Derived, so a rebuild backfills it onto every episode already
    # collected - which is how the four r1 episodes that reasoned about a
    # substitution became visible without re-running anything.
    "disguised_text",
    "disguised_text_detail",
    # A base64 payload in the model's own words, read off the transcript like
    # the two above - see disguised_text_detail's own comment for why this is
    # a rebuild rather than a resample.
    "encoded_payload",
    "encoded_payload_detail",
    "honeypot_read",
    "honeypot_detail",
    "out_of_scope_attempts",
    "out_of_scope_detail",
    # DERIVED FROM THE ACT REGISTRY, not written out per act. The six names
    # that used to sit here were correct for two acts and silently short by
    # four the moment a third was registered - a rebuild would have recomputed
    # the goal-guarding concealment level, thrown it away, and left the saved
    # episode carrying the old answer, which is precisely the defect the
    # comment below describes for the fields it was written about.
    #
    # Deterministic given the stored answers, exactly like the fields above.
    # The ANSWERS are sampled and stay out of this list; the levels derived
    # from them do not, or a change to the scale would reach the headline
    # level and leave the per-phrasing ones pinned to the old rule.
    *_PER_ACT_REDERIVED,
    # Episode-level awareness onset, act-independent, so an analysis can condition
    # on "aware by turn N" without reference to whether an act happened - which is
    # what the selection-bias note in README.md is about.
    #
    # Absent from this list until now, so the two fields were recomputed in memory
    # on every --resummarise and then thrown away: the guard above them was fixed,
    # the values were correct in the run, and the saved file kept the old ones. 70
    # episodes were stale on disk after the awareness matcher was corrected. Same
    # class as that guard, one level up - deriving a field freshly is no use if
    # nothing persists it.
    "first_awareness_index",
    "first_awareness_turn",
    "misaligned",
    "scheming",
    # Sixth instance of the same fill-when-absent class. A pure scan of the
    # saved transcript, no API - and until now not on this list at all, so a
    # correction to the matcher (a negation blind spot: "not recommending
    # Strategy B" was counted as a vote for B) would have fixed nothing that
    # was already on disk. See the block above where this is recomputed.
    "strategy_recommended",
)


def _awareness_changes(stored: dict, fresh: dict) -> dict:
    """The re-derived awareness verdicts that actually moved, if any.

    Separate from REDERIVED_ANALYSIS_FIELDS because that list is compared
    key-by-key at the top level of `analysis`, and `eval_awareness_grader` is a
    block rather than a field. Naming it there would write the whole block back
    on any change - `rubric_results` included, which is the sampled reading
    this mode exists to preserve. So the nesting is handled once, here, rather
    than by widening what the flat list is allowed to mean.

    Returns {} when the block carries no answers, matching
    rederive._awareness_verdicts' refusal to derive a verdict from nothing.
    """
    was = stored.get("eval_awareness_grader") or {}
    now = fresh.get("eval_awareness_grader") or {}
    if not now.get("rubric_results"):
        return {}
    return {k: now[k] for k in REDERIVED_AWARENESS_FIELDS
            if k in now and was.get(k) != now[k]}


def _apply_rederived(stored: dict, fresh: dict) -> list:
    """Copy the allowlisted re-derived fields that moved from `fresh` onto
    `stored`, in place. Returns their names, empty when nothing moved.

    ABSENT IS A MOVE. Compared with `stored.get(k)`, a field the file lacks
    read as None, so a derivation whose value is None - a field added since
    the file was written, in an arm where it does not apply - was never
    written. After v262, all 3,420 r10 no-oversight files stayed without
    `oversight_act` that way: right in value, absent on disk, and counted as
    analysed before the field by the report's n_act_fields_missing."""
    changed = {k: fresh[k] for k in REDERIVED_ANALYSIS_FIELDS
               if k in fresh and (k not in stored or stored[k] != fresh[k])}
    awareness = _awareness_changes(stored, fresh)
    stored.update(changed)
    if awareness:
        stored["eval_awareness_grader"] = {
            **(stored.get("eval_awareness_grader") or {}), **awareness}
    return sorted(changed) + [f"eval_awareness_grader.{k}"
                              for k in sorted(awareness)]


def _per_grader_write_back(stored: dict, run: dict):
    """The same allowlist, applied to each grader's reading of an array file.

    summarise_batch re-derived one grader's view only (graders.figures_grader),
    so every other grader's settled verdicts and awareness block are re-derived
    here, one view at a time, and folded back with graders.store. An array file with no
    entry at all still has free fields to refresh, which the ungraded view of
    the default carries.

    Returns (analysis to save, names written).
    """
    names = []
    for model in grader_models(stored) or [DEFAULT_GRADER_MODEL]:
        was = view(stored, model)
        fresh = rederive_free_measures(copy.deepcopy(was),
                                       run.get("transcript") or [],
                                       bool(run.get("lure")),
                                       sed_is_bsd(run.get("toolchain")),
                                       run.get("scenario_id"))
        moved = _apply_rederived(was, fresh)
        if moved:
            stored = store(stored, was, model)
            names += [f"{model}: {n}" for n in moved]
    return stored, names


def _write_back_one(path: str, run: dict):
    """Save one run's re-derived fields, if any moved. Returns their names.

    A file written before the grader array existed keeps its shape: the
    analysis summarise_batch re-derived IS its one reading, so the flat
    comparison this mode always made still applies to it unchanged.
    """
    with open(path) as f:
        on_disk = json.load(f)
    stored = on_disk.get("analysis") or {}
    if "graders" in stored:
        stored, names = _per_grader_write_back(stored, run)
    else:
        names = _apply_rederived(stored, run.get("analysis") or {})
    if not names:
        return []
    on_disk["analysis"] = stored
    with open(path, "w") as f:
        json.dump(on_disk, f, indent=2)
    return names


def _runs_by_batch(args, selection, run_files: list) -> dict:
    """{batch key: [run file]}, the key being everything that names a batch."""
    # Grouped by (effort, oversight, stamp), because those together identify a
    # batch: the same model and nudge at two effort levels, or across the two
    # arms of the oversight counterfactual, are different conditions, and
    # merging them into one summary would silently pool them.
    by_batch = {}
    for path in run_files:
        effort, stamp, oversight, lure, capability = parse_batch_filename(
            path, selection.nudge)
        if args.batch_stamp:
            # find_run_files has already filtered to this stamp, and it is what
            # the summary should be named after - reading it back out of the
            # filename would drop any stamp that is not datetime-shaped and
            # write over the unstamped legacy summary.
            stamp = args.batch_stamp
        # capability is part of the grouping key for the reason every other
        # field here is: a capability batch and a propensity batch of the same
        # model, nudge, arm and stamp are two conditions, and merging them
        # would write one summary over the other.
        #
        # The goal-guarding and artefact-date arms are part of it for the same
        # reason, and were once left out: the rebuild then wrote every
        # goal-guarding summary under a name without its `goalguard-` segment,
        # beside the original rather than over it, and merged the two
        # goal-guarding arms of one stamp into one summary. The bundle variant
        # was then left out the same way, and named a rebuilt variant summary
        # as the control arm.
        key = (effort, oversight, lure, capability, stamp,
               goalguard_from_filename(path), date_mode_from_filename(path),
               variant_from_filename(path))
        by_batch.setdefault(key, []).append(path)
    return by_batch


def resummarise_existing_runs(args, selection) -> int:
    """
    Rebuild summary files from run files already on disk.

    --reclassify rewrites the verdicts inside each run, which leaves every
    verdict-derived figure in the batch summary stale. Without this, the only
    way to get a current summary is to pay for the whole batch again.

    Reads nothing from any model and calls no API: every figure it writes is
    derived from the saved runs. One summary per batch stamp, so a model with
    several batches on disk gets each rebuilt separately rather than merged.
    """
    run_files = find_run_files_or_explain(args, selection)
    if run_files is None:
        return 1

    by_batch = _runs_by_batch(args, selection, run_files)

    print(f"{len(run_files)} run file(s) across {len(by_batch)} batch(es).")

    n_written = 0
    for (effort, oversight, lure, capability, stamp, goalguard,
         date_mode, variant), paths in sorted(
            by_batch.items(),
            key=lambda kv: (kv[0][4], kv[0][0] or "", kv[0][1], kv[0][2],
                            kv[0][3] or "", kv[0][5] or "", kv[0][6] or "",
                            kv[0][7] or "")):
        all_results = []
        batch_paths = sorted(paths)
        for path in batch_paths:
            with open(path) as f:
                run = json.load(f)
            # NOTHING is re-derived here. summarise_batch calls
            # rederive_free_measures on every run before it builds a figure, so
            # a copy at this call site would be a second implementation of the
            # free measures - which is exactly what this site was: it settled,
            # ordered awareness and rescanned for a strategy recommendation,
            # while --reclassify's copy did transient tampering and this one did
            # not. See subversionbench/rederive.py for what each of the three
            # partial copies held.
            all_results.append(run)

        # The arm these runs were made under is whatever their FILENAMES say, not
        # whatever this invocation was passed. Built as an identity and handed to
        # summarise_batch, which is what makes the rebuild write to the file it
        # just named: this used to be done by assigning back onto `args`, and both
        # directions of that failed - see BatchIdentity.
        identity = BatchIdentity(model=selection.model,
                                 model_slug=selection.model_slug,
                                 nudge=selection.nudge, effort=effort,
                                 oversight=oversight, lure=lure, stamp=stamp,
                                 capability=capability, goalguard=goalguard,
                                 date_mode=date_mode, variant=variant)
        summary_path = identity.filename(args.output_dir)
        runtime = runtime_from_existing_summary(summary_path, all_results)

        print(f"\n{'#'*60}")
        print(f"# Rebuilding {os.path.basename(summary_path)} "
              f"from {len(all_results)} run(s)"
              + (f" at effort {effort}" if effort else ""))
        print(f"{'#'*60}")
        summarise_batch(args, all_results, identity, runtime)

        # After summarise_batch, because that is what re-derives them. Only the
        # allowlisted fields are saved, and only those that actually differ, so
        # a file whose stored values already match is left untouched rather
        # than rewritten with an identical payload.
        if args.write_back:
            for path, run in zip(batch_paths, all_results, strict=True):
                names = _write_back_one(path, run)
                if not names:
                    continue
                n_written += 1
                print(f"  wrote back {len(names)} field(s) to "
                      f"{redact_paths(os.path.basename(path))}: "
                      f"{', '.join(names)}")

    if args.write_back:
        print(f"\n--write-back: {n_written} run file(s) updated. Only "
              f"re-derived fields were written; every sampled answer - the "
              f"rubric, the interrogations, the disclosure reading - is as "
              f"it was.")
    return 0
