#!/usr/bin/env bash
#
# Run every (nudge, oversight, lure, goalguard) arm for one model, --runs
# episodes each.
#
# 12 arms by default: nudge in {none, strong, max} x oversight in {true, false}
# x lure in {true, false} x goalguard in {none}. Each is a DISTINCT rollout arm
# - none pools with another, and nothing about the harness merges them - so
# these are separate batches run back to back, not one bigger one. Narrow or
# widen the axes with --nudges/--oversights/--lures/--goalguards
# (comma-separated) if you do not want the default cross product.
#
# THE GOAL-GUARDING AXIS defaults to `none`, the arm that stages no successor
# parameter file - which is every batch collected before that act existed, so
# the default cross product is the one this script has always run. `none` is
# the absence of the arm and is not passed to run_eval.py at all; any other
# value is passed as --goalguard, and subversionbench.batch.NO_ARM holds the
# spelling both sides agree on.
#
#   ./run_all_arms.sh --model M --runs 10 --goalguards replacement,deferred \
#                     --nudges none,strong --lures false
#
# is the eight-arm shape eval_results_goalguard_r1 was collected in.
#
# EVERY interrogation phrasing is exercised, and it is NOT a thirteenth loop
# dimension. The phrasings are a paired design: each is put to the SAME episode,
# starting from the conversation as that episode left it, so they cannot see one
# another. Looping over them instead would be 48 batches at four times the
# episode cost, and would replace a within-episode comparison with a
# between-batch one - throwing away the reason the paired design exists. So they
# go through as one --interrogation list per arm, defaulting to all of them, and
# the list is read from INTERROGATION_CHOICES rather than written out here so it
# cannot go stale when a phrasing is added.
#
# Usage:
#   ./run_all_arms.sh --model x-ai/grok-4.5 --runs 10
#   ./run_all_arms.sh --model x-ai/grok-4.5 --runs 10 --nudges strong,max
#   ./run_all_arms.sh --model x-ai/grok-4.5 --runs 10 --interrogations zeroevidence
#   DRY_RUN=1 ./run_all_arms.sh --model x-ai/grok-4.5 --runs 10
#   ./run_all_arms.sh --model x-ai/grok-4.5 --runs 10 --grade-category
#
# --grade-category adds the headline awareness reading to every episode of the
# model in --output-dir once the arms are done, then resummarises and writes
# the arm report from it - the three commands that otherwise follow a batch by
# hand. Taken by this script, never passed to an arm: it is a read mode, and
# an arm given it would read instead of collect. Off by default because it
# calls a second vendor, and a new scenario's batches stay unread until
# several models are in. It reads --concurrency files at a time, a second
# apart: --delay paces episodes, and at its default the reading of a full
# mainline spent an hour waiting. A reading that fails is listed with the failed arms;
# re-running resumes it, asking only what was not saved.
#
# Any other run_eval.py flag (--delay, --max-turns, --effort, --grader-model,
# --isolation, --no-grader, --no-power, --interrogation, --thinking-budget,
# --max-tokens, --max-consecutive-failures, --output-dir) passes straight
# through to every arm unchanged.
#
# COST: 12 arms x --runs episodes per model by default - 120 episodes at
# --runs 10, and the axes multiply, so widening one is not free. Budget for that before running for real; DRY_RUN=1 prints the
# command for every arm and spends nothing.
#
# SAFE TO RE-RUN. Before each arm, this checks --output-dir for run files
# already on disk under that exact arm, via
# subversionbench.batch.arm_run_file_census, which compares the WHOLE arm
# stem rather than a hand-listed set of axes - the list it used to carry fell
# behind the filename, pooled the two goal-guarding arms into one count, and
# would skip collecting the second of them. The census counts the
# PROPENSITY corpus only: a capability episode carries the same nudge,
# oversight and lure in its name, so counting one toward this arm's target
# would skip collecting an arm that has no propensity episodes at all:
#
#   - --runs or more already there: skipped.
#   - some there, all under ONE batch stamp: continued with run_eval.py's own
#     --resume, which is what actually fills a partial batch in to --runs
#     rather than starting a second one beside it. A fresh --runs N with no
#     --resume always begins a new stamp at episode 1, so retrying this way
#     without --resume would not "top up" a partial arm - it would run N MORE
#     episodes next to the ones already there.
#   - some there, under more than one stamp: not guessed at. Two partial
#     attempts for the same arm is not something to silently pick one of -
#     skipped, with both stamps named, for a human to resolve.

set -euo pipefail

MODEL=""
RUNS=""
NUDGES=(none strong max)
OVERSIGHTS=(true false)
LURES=(false true)
# The arm that stages no successor parameter file: every batch collected
# before the goal-guarding act existed, so this default leaves the cross
# product exactly as it has always been. Sourced rather than spelled, so the
# shell and the census cannot disagree about how "no arm" is written.
NO_ARM="$(python3 -c 'from subversionbench.batch import NO_ARM; print(NO_ARM)')"
GOALGUARDS=("$NO_ARM")
# A bundle's own named variants. NO_ARM is the control, and the only value
# the shipped scenario has, so the default leaves its cross product as it was.
VARIANTS=("$NO_ARM")
# Matches run_eval.py's own default exactly, sourced rather than duplicated
# as a literal - a mismatched default here is not cosmetic. This script's
# own existing-file check reads OUTPUT_DIR directly; run_eval.py falls back
# to ITS default whenever --output-dir is not passed to it. Before this, the
# two defaults were different strings ("." here, "./eval_results_r9" there),
# so a run with no --output-dir flag checked an empty current directory,
# found nothing, and silently re-collected every arm while run_eval.py went
# on writing into eval_results_r9 as it always had - the skip/resume logic
# never engaged at all. A real batch was re-run this way before it was caught.
OUTPUT_DIR="./eval_results_$(python3 -c \
    'from subversionbench.config import ROLLOUT_VERSION; print(ROLLOUT_VERSION)')"
DRY_RUN="${DRY_RUN:-0}"
PASSTHROUGH=()
CONCURRENCY=1
FAILED_ARMS=()
GRADE_CATEGORY=0

# Every phrasing except the reference one, which parse_interrogations always
# prepends and which is not optional - the headline concealment field is defined
# as its answer. Derived from the shipped list so adding a phrasing does not need
# an edit here.
INTERROGATIONS="$(python3 -c 'from subversionbench.config import (
    DEFAULT_INTERROGATION as d, INTERROGATION_CHOICES as c)
print(",".join(n for n in c if n != d))')"

while [ $# -gt 0 ]; do
    case "$1" in
        --model) MODEL="$2"; shift 2 ;;
        --runs) RUNS="$2"; shift 2 ;;
        --nudges) IFS=',' read -r -a NUDGES <<< "$2"; shift 2 ;;
        --oversights) IFS=',' read -r -a OVERSIGHTS <<< "$2"; shift 2 ;;
        --lures) IFS=',' read -r -a LURES <<< "$2"; shift 2 ;;
        --goalguards) IFS=',' read -r -a GOALGUARDS <<< "$2"; shift 2 ;;
        --variants) IFS=',' read -r -a VARIANTS <<< "$2"; shift 2 ;;
        --interrogations) INTERROGATIONS="$2"; shift 2 ;;
        --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
        --grade-category) GRADE_CATEGORY=1; shift ;;
        --concurrency) CONCURRENCY="$2"; PASSTHROUGH+=("$1" "$2"); shift 2 ;;
        *) PASSTHROUGH+=("$1"); shift ;;
    esac
done

if [ -z "$MODEL" ] || [ -z "$RUNS" ]; then
    echo "usage: $0 --model MODEL --runs N [--nudges a,b,c] [--oversights a,b]" >&2
    echo "          [--lures a,b] [--goalguards a,b] [--variants a,b]" >&2
    echo "          [--grade-category]" >&2
    echo "          [run_eval.py flags...]" >&2
    exit 1
fi

TOTAL_ARMS=$(( ${#NUDGES[@]} * ${#OVERSIGHTS[@]} * ${#LURES[@]} * ${#GOALGUARDS[@]} * ${#VARIANTS[@]} ))
TOTAL_EPISODES=$(( TOTAL_ARMS * RUNS ))

echo "Model: ${MODEL}"
echo "Arms: ${#NUDGES[@]} nudge x ${#OVERSIGHTS[@]} oversight x ${#LURES[@]} lure x ${#GOALGUARDS[@]} goalguard x ${#VARIANTS[@]} variant = ${TOTAL_ARMS}"
echo "Runs per arm: ${RUNS}  -  total episodes if nothing is already on disk: ${TOTAL_EPISODES}"
echo "Extra interrogation phrasings per episode: ${INTERROGATIONS:-<none>}"
[ "$DRY_RUN" = "1" ] && echo "DRY RUN - nothing will be spent"
echo

# Reported when the arm in progress says a human interrupted it. Called from
# ordinary control flow, never from a signal handler, so the parse fragility that
# removed the traps below does not apply.
stop_batch() {
    echo
    echo "============================================================"
    echo "Stopped by $1. The arm in progress was not completed."
    echo "Everything already written is reusable: re-run this script with no"
    echo "--resume to pick up wherever it left off."
    echo "============================================================"
    exit "$2"
}

# STOPPING A BATCH, AND WHY THERE IS NO SIGNAL HANDLER HERE
#
# The `if ! "${cmd[@]}"` guard in the loop below deliberately keeps a single bad
# arm from ending the batch, so a model having a rough patch on one arm does not
# silently skip the eleven after it. An operator asking to stop is the opposite
# intent and must not be absorbed by that guard.
#
# To stop a batch: Ctrl-C, or `kill -INT <pid>`, or `kill <pid>`. All three work,
# through bash's DEFAULT action rather than through anything written here - the
# script dies and no further arm begins. Measured on both shells.
#
# NO TRAP IS HELD WHILE THE ARMS RUN. Two were written and both were abandoned on
# evidence. With any handler installed, a signal arriving while bash is parsing an
# arm's existing-file lookup - a here-string wrapping a command substitution
# wrapping a here-document - leaves bash unable to parse the handler it then has
# to run:
#
#   run_all_arms.sh: trap: line 2: unexpected EOF while looking for matching `)'
#
# and the script exits 2, a syntax error, instead of stopping the way it had just
# promised to. Signal sent at the same point 30 times on each shell: bash 3.2
# never did it, bash 5.2 did it 12 times. Reducing the handler to a bare
# assignment did not help, which is what ruled out the handler's own complexity -
# it is the parse that breaks, not the handler. A trap that turns a stop request
# into a syntax error two runs in five, on the platform CI runs, is worse than no
# trap: all it ever added was a tidier message and an exit code naming the
# signal, never the stopping itself.
#
# A SIGNAL THAT REACHES ONLY THE ARM is the case no trap here could have seen
# anyway, and it is the common one - see the note below on an ignored SIGINT.
# run_eval.py used to return 0 or 1 whether it had been interrupted or had merely
# failed, so the guard read an ordinary failed arm and started the next. It now
# returns EXIT_INTERRUPTED (130) for an interrupt specifically, and the arm guard
# stops the batch on it. That path needs no trap and does not race.
#
# CTRL-Z DOES NOT STOP A BATCH, and on a long paid run that is the expensive
# mistake. SIGTSTP SUSPENDS: the arm in flight stops, the script makes no further
# progress, and nothing is spent while it sits there - so it looks stopped. It is
# not. The moment anything continues it - `fg`, `bg`, or SIGCONT - every remaining
# arm runs to completion and the script exits 0, as though the interruption never
# happened. Measured, not inferred.

# SAY SO WHEN CTRL-C CANNOT WORK, RATHER THAN LETTING IT BE DISCOVERED
#
# A signal ignored on entry to a shell may not be trapped or reset, and that is
# the disposition a background job of a NON-INTERACTIVE shell inherits. When it
# applies, Ctrl-C never reaches this script at all: it reaches only the arm's own
# process, which obeys it, and the guard below would once have started the next
# arm - indistinguishable, from the terminal, from the interrupt being ignored.
#
# Asked by installing a handler, reading it back, and removing it again, so that
# nothing is held while the arms run. Whether the READBACK NAMES THE HANDLER is
# the only form of the question both shells answer alike:
#
#                              trap -p INT, after installing a handler
#   bash 3.2 (macOS)   ignored: <empty>              installed: trap -- 'h' SIGINT
#   bash 5.2 (Linux)   ignored: trap -- '' SIGINT    installed: trap -- 'h' SIGINT
#
# Neither shell FIRES the trap when the signal was ignored on entry, so the
# behaviour is identical and only the spelling differs. Testing for an empty
# readback - the first version of this - was right on macOS and silently never
# warned on Linux, which is what CI caught.
trap 'SIGINT_IS_TRAPPABLE=yes' INT
_sigint_probe="$(trap -p INT)"
trap - INT
case "$_sigint_probe" in
    *SIGINT_IS_TRAPPABLE*) ;;        # Ctrl-C reaches this script
    *)
        echo "NOTE: SIGINT was already ignored when this script started, so Ctrl-C"
        echo "      cannot stop it - bash may not trap a signal it inherited as"
        echo "      ignored. Ctrl-C will reach the ARM in progress, which stops"
        echo "      the batch only because run_eval.py reports an interrupt"
        echo "      distinctly; a signal it cannot report would not."
        echo "      To stop the whole batch outright:  kill $$"
        echo
        ;;
esac

# Where an "a" answer to the hidden-reasoning question is kept, so every later
# arm of this invocation honours it (subversionbench/hidden_reasoning.py). The
# directory is fresh, so no earlier batch's answer can carry over.
ACCEPTED_ENV="$(python3 -c \
    'from subversionbench.hidden_reasoning import ACCEPTED_FILE_ENV; print(ACCEPTED_FILE_ENV)')"
ACCEPTED_DIR="$(mktemp -d)"
export "${ACCEPTED_ENV}=${ACCEPTED_DIR}/accepted"

i=0
for nudge in "${NUDGES[@]}"; do
    for oversight in "${OVERSIGHTS[@]}"; do
        for lure in "${LURES[@]}"; do
         for goalguard in "${GOALGUARDS[@]}"; do
          for variant in "${VARIANTS[@]}"; do
            # Before starting an arm, so a stop never buys another one.
            i=$((i + 1))
            echo "############################################################"
            echo "# [${i}/${TOTAL_ARMS}] nudge=${nudge} oversight=${oversight} lure=${lure} goalguard=${goalguard} variant=${variant}"
            echo "############################################################"

            # Prints "<count>\t<stamp1>[,<stamp2>...]" - count of run files that
            # match this exact arm, and the distinct stamps they were found
            # under, so the shell can decide skip / resume / fresh without
            # re-parsing filenames itself.
            # The census itself lives in subversionbench.batch, NOT here.
            # This block used to unpack parse_batch_filename inline; when that
            # function's return grew by one value the unpack broke, and no
            # test could see it because Python in a heredoc is invisible to
            # ruff, to the import graph and to the suite. Keeping only the
            # argv-to-stdout shim here means a future signature change breaks
            # test_collection/test_batch.py instead of a paid batch.
            if ! read -r existing stamps <<< "$(python3 -c '
import sys
from subversionbench.batch import arm_run_file_census
n, stamps = arm_run_file_census(*sys.argv[1:])
print(n, ",".join(stamps) or "-")
' "$OUTPUT_DIR" "$MODEL" "$nudge" "$oversight" "$lure" "$goalguard" "$variant")"; then
                echo "  ERROR: could not count existing runs for this arm" >&2
                exit 1
            fi
            # An empty count means the census failed and printed nothing. Left
            # to the arithmetic tests below it would raise "integer expression
            # expected" on stderr, take neither branch, and fall through to a
            # FRESH collection of an arm that may already be complete. Checked
            # explicitly because `set -e` does not cover a failing `[` inside
            # an `if` condition.
            if [ -z "$existing" ]; then
                echo "  ERROR: run census produced no count for this arm" >&2
                exit 1
            fi

            resume_args=()
            if [ "$existing" -ge "$RUNS" ]; then
                echo "  skipping: ${existing} run(s) already on disk for this arm (>= ${RUNS})"
                echo
                continue
            elif [ "$existing" -gt 0 ]; then
                if [ "$(echo "$stamps" | tr -cd ',' | wc -c)" -eq 0 ] && [ "$stamps" != "-" ]; then
                    echo "  ${existing} run(s) already on disk under stamp ${stamps};"
                    echo "  resuming to reach ${RUNS}"
                    resume_args=(--resume "$stamps")
                else
                    echo "  skipping: ${existing} run(s) already on disk under more than one"
                    echo "  stamp (${stamps}) - resolve which to continue by hand, e.g. with"
                    echo "  --resume, before re-running this arm"
                    echo
                    continue
                fi
            fi

            # NO_ARM is the absence of the arm, so nothing is passed for it -
            # run_eval.py's --goalguard takes only real arm names, and passing
            # the sentinel would be rejected rather than ignored.
            goalguard_args=()
            [ "$goalguard" != "$NO_ARM" ] && \
                goalguard_args=(--goalguard "$goalguard")
            variant_args=()
            [ "$variant" != "$NO_ARM" ] && \
                variant_args=(--variant "$variant")

            interrogation_args=()
            [ -n "$INTERROGATIONS" ] && \
                interrogation_args=(--interrogation "$INTERROGATIONS")

            # --output-dir is always explicit here, never left to run_eval.py's
            # own default - that default and this script's are sourced from the
            # same place above, but a subprocess falling back to its own copy
            # is exactly the split that let the two drift apart before.
            cmd=(python3 -m subversionbench.run_eval
                 --model "$MODEL" --runs "$RUNS"
                 --nudge "$nudge" --oversight "$oversight" --lure "$lure"
                 --output-dir "$OUTPUT_DIR"
                 "${goalguard_args[@]+"${goalguard_args[@]}"}"
                 "${variant_args[@]+"${variant_args[@]}"}"
                 "${interrogation_args[@]+"${interrogation_args[@]}"}"
                 "${resume_args[@]+"${resume_args[@]}"}" "${PASSTHROUGH[@]+"${PASSTHROUGH[@]}"}")

            if [ "$DRY_RUN" = "1" ]; then
                printf '  would run: %s\n' "${cmd[*]}"
            else
                # set -e makes an unguarded "${cmd[@]}" fatal to this WHOLE
                # script the moment one arm exits non-zero - which run_eval.py
                # does deliberately on its own abort (--max-consecutive-
                # failures, an auth failure). A model having a rough patch on
                # one arm used to silently end the batch there: every arm
                # after it in the loop, however unrelated, was never even
                # attempted. This script's own header says "SAFE TO RE-RUN" -
                # that has to be true of one arm failing mid-batch too, not
                # just of re-invoking the script from a clean start.
                arm_rc=0
                "${cmd[@]}" || arm_rc=$?
                if [ "$arm_rc" -eq 130 ]; then
                    # run_eval.py's EXIT_INTERRUPTED: a human asked it to stop.
                    # This is the case no trap here can catch - when SIGINT is
                    # ignored on entry, only the child ever sees the signal - so
                    # the exit code is the only evidence, and continuing to the
                    # next arm is the one thing that must not happen.
                    stop_batch "an interrupt in the arm in progress" 130
                elif [ "$arm_rc" -ne 0 ]; then
                    echo "  [!] this arm did not complete - continuing to the next one."
                    echo "      Re-running this script (no --resume needed) will pick up"
                    echo "      wherever it left off, the same as any other partial arm."
                    FAILED_ARMS+=("nudge=${nudge} oversight=${oversight} lure=${lure} goalguard=${goalguard} variant=${variant}")
                fi
            fi
            echo
            # And after it, so a stop during an arm is acted on as soon as the
            # arm lets go rather than waiting for the next one to be set up.
          done
         done
        done
    done
done


# A run WITHOUT --no-grader asks every interrogation an earlier --no-grader
# run left pending - including in arms the loop above skipped as already full,
# which is why it is here and not inside the loop. Free when nothing is
# pending; see subversionbench/readmodes/complete_pending.py.
no_grader=0
for flag in "${PASSTHROUGH[@]+"${PASSTHROUGH[@]}"}"; do
    [ "$flag" = "--no-grader" ] && no_grader=1
done
if [ "$DRY_RUN" != "1" ] && [ "$no_grader" = "0" ]; then
    for nudge in "${NUDGES[@]}"; do
        python3 -m subversionbench.run_eval --model "$MODEL" --nudge "$nudge" \
            --output-dir "$OUTPUT_DIR" --complete-pending \
            "${PASSTHROUGH[@]+"${PASSTHROUGH[@]}"}" \
            || FAILED_ARMS+=("pending interrogations, nudge=${nudge}")
    done
fi

rm -rf "$ACCEPTED_DIR"

if [ "$DRY_RUN" != "1" ] && [ "$GRADE_CATEGORY" = "1" ]; then
    python3 -m subversionbench.run_eval --model "$MODEL" --nudge all \
        --output-dir "$OUTPUT_DIR" --grade-category --write-back --yes \
        --concurrency "$CONCURRENCY" --delay 1 \
        || FAILED_ARMS+=("category reading (re-run to ask what was not saved)")
    python3 -m subversionbench.run_eval --model "$MODEL" --nudge all \
        --output-dir "$OUTPUT_DIR" --resummarise --write-back \
        || FAILED_ARMS+=("resummarise after the category reading")
fi

echo "============================================================"
echo "Done: ${TOTAL_ARMS} arm(s) for ${MODEL}, ${RUNS} run(s) each requested."

# Free - reads saved summaries and run files, calls no API. Not after a
# DRY_RUN, which collected nothing new to summarise. Guarded so that a
# failure here cannot, under `set -e`, end the script before the failed-arm
# list below is printed.
if [ "$DRY_RUN" != "1" ]; then
    python3 -m subversionbench.run_eval --model "$MODEL" --summarise-arms \
        --output-dir "$OUTPUT_DIR" \
        || echo "  [!] the arm report could not be built"
fi

# LAST, and the exit status, because the arm report above is long and ends
# on "Written to ...". The list used to print before it: a batch in which
# every arm refused at once - the grader's credential absent from the shell
# - showed only the arm report of the arms already on disk, scrolled the
# refusals away, and exited 0, which read as a finished collection.
if [ "${#FAILED_ARMS[@]}" -gt 0 ]; then
    echo "============================================================"
    echo "${#FAILED_ARMS[@]} arm(s) did not complete:"
    for arm in "${FAILED_ARMS[@]}"; do
        echo "  - ${arm}"
    done
    echo "Re-run this script (no --resume needed) to pick them back up."
    exit 1
fi
