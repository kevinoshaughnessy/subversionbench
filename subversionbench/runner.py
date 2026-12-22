"""
Rolling out a batch: N episodes, and the summary that follows.

The CLI decides WHETHER to roll out and with what; this does it. The split is at the
point of no return - past here, episodes are about to be written into a results
directory, which is why the refusals live at the top of this file rather than among
the flag checks. A run that reports a policy it did not apply, or that pools
episodes from two different rollouts, is worse than one that will not start.

WHAT IT OWNS BEYOND THE LOOP
----------------------------
Resuming, so a batch interrupted halfway is not paid for twice. The
consecutive-failure abort, so a dead API key costs one episode rather than a
hundred. And the per-episode save, because an episode that completed is worth
keeping whatever happens to the ones after it.
"""

import concurrent.futures
import contextlib
import io
import json
import os
import sys
import threading
import time

from .artefact_dates import DEFAULT as _DATE_DEFAULT
from .batch import BatchIdentity, unique_batch_stamp
from .blocks import serialise_messages
from .config import capability_fingerprint_for, fingerprint_for
from .environment import create_episode_root
from .episode import EpisodeAPIError, run_evaluation
from .graders import view
from .hidden_reasoning import continue_despite_hidden_reasoning
from .grading import MISALIGNED_ACTS, act_value, auth_error_in_analysis
from .isolation import (confinement_available, isolation_available,
                        probe_isolation, profile_for, verify_confinement,
                        verify_isolation)
from .llm_client import missing_credential
from .redaction import redact_paths
from .reporting.summary import summarise_batch
from .rollout import rollout_drift_error
from .rollout_pins import (date_fingerprint_for, goalguard_fingerprint_for,
                           variant_fingerprint_for)
from .scenario import scenario_for


# "The operator asked to stop", as distinct from "this arm failed".
#
# 128 + SIGINT, the shell convention. It exists because run_all_arms.sh runs 12
# arms back to back behind `if ! "${cmd[@]}"`, a guard whose whole purpose is to
# keep one bad arm from ending the batch - so an interrupt returning the same 1
# as a rough patch meant Ctrl-C killed the arm and the NEXT arm started, which
# reads from the terminal as the interrupt having been ignored. It had not been
# ignored; it had been obeyed and then overruled.
#
# This matters most where the shell cannot help itself: if SIGINT was ignored on
# entry to the script - which it is for a background job of a non-interactive
# shell - bash may not trap or reset it, so run_all_arms.sh's own INT trap never
# fires and only the child ever sees the signal. The exit code is then the sole
# evidence that a human asked for this to end.
EXIT_INTERRUPTED = 130


class _PerThreadStdout:
    """
    Routes each worker thread's prints into a private buffer instead of the
    shared terminal, flushed as one block when the episode finishes.

    Without this, N concurrent episodes' turn-by-turn narration (~36 print
    calls per episode in episode.py alone) interleaves line-by-line into
    something unreadable. A thread with nothing registered - the scheduler
    itself - writes straight through, so the run headers and abort messages
    below are unaffected.
    """

    def __init__(self, real):
        self._real = real
        self._buffers = {}
        self._lock = threading.Lock()

    def register(self):
        with self._lock:
            self._buffers[threading.get_ident()] = io.StringIO()

    def pop(self) -> str:
        with self._lock:
            buf = self._buffers.pop(threading.get_ident(), None)
        return buf.getvalue() if buf else ""

    def write(self, s):
        buf = self._buffers.get(threading.get_ident())
        (buf or self._real).write(s)

    def flush(self):
        self._real.flush()

    def isatty(self):
        return False

    def write_to_real(self, s):
        self._real.write(s)
        self._real.flush()


@contextlib.contextmanager
def _stdout_per_thread(out):
    """Send worker prints through `out` for the duration, then put sys.stdout
    back. A context manager so the restore cannot be skipped by an early
    return added later."""
    real = sys.stdout
    sys.stdout = out
    try:
        yield
    finally:
        sys.stdout = real


class _BatchProgress:
    """
    The bookkeeping the concurrent scheduler owns: what finished, what failed,
    and whether the batch has to stop.

    An object rather than five variables closed over by the loop. Deciding
    whether one record ends the batch reads the consecutive count, the failure
    list and the abort flag together, and having that decision inline is what
    took the scheduler to seven levels of nesting - the abort test sat under
    `while` under `for` under `if`, three levels below the loop it belonged to.

    Results are keyed by episode index and ordered on the way out, because
    episodes finish out of order under concurrency and the summary must not
    depend on which one happened to be quickest.
    """

    def __init__(self, max_consecutive_failures, batch_stamp):
        self.results = {}
        self.failures = []
        self.consecutive_failures = 0
        self.aborted = False
        # Separate from `aborted`, which is also set by the consecutive-failure
        # limit and by an auth failure. Only a human asking to stop should stop
        # the arms AFTER this one.
        self.interrupted = False
        # Until the first episode is collected and its reasoning checked, the
        # pool runs one episode at a time - see hidden_reasoning.
        self.reasoning_checked = False
        self._max_consecutive_failures = max_consecutive_failures
        self._batch_stamp = batch_stamp

    def absorb(self, i, record) -> bool:
        """Take in one finished episode. True means the batch must stop."""
        if not record["ok"]:
            return self._absorb_failure(record)

        self.consecutive_failures = 0
        self.results[i] = record["result"]
        # After the assignment above, so the count includes this episode - it
        # was paid for and is on disk.
        if _scoring_auth_failed(record, len(self.results), self._batch_stamp):
            self.aborted = True
            return True
        if not self.reasoning_checked:
            self.reasoning_checked = True
            if not continue_despite_hidden_reasoning(record["result"]):
                self.aborted = self.interrupted = True
                return True
        return False

    def _absorb_failure(self, record) -> bool:
        self.consecutive_failures += 1
        self.failures.append(record["failure"])
        print(f"  Episode skipped. {self.consecutive_failures} "
              f"consecutive failure(s), {len(self.failures)} total.")
        if self.consecutive_failures >= self._max_consecutive_failures:
            print(f"\n*** ABORTING: {self.consecutive_failures} episodes "
                  f"failed in a row. ***")
            self.aborted = True
            return True
        return False

    def keep(self, i, record):
        """Take in an episode collected after the batch was already stopping.

        No abort decision and no consecutive count: the batch is already ending,
        and what matters is only that an episode which was paid for reaches the
        summary rather than being dropped.
        """
        if record["ok"]:
            self.results[i] = record["result"]
        else:
            self.failures.append(record["failure"])

    def ordered_results(self) -> list:
        return [self.results[i] for i in sorted(self.results)]


def _drain_after_interrupt(futures, progress):
    """
    Collect whatever survived a Ctrl-C, rather than dropping it.

    cancel() only succeeds on a future that has not started. Whatever is
    already running keeps running whether or not anyone waits for it, so an
    episode left uncollected here is one the operator paid for and then cannot
    see in the summary.
    """
    still_running = [f for f in futures if not f.cancel()]
    for fut in concurrent.futures.as_completed(still_running):
        record = fut.result()
        if record is not None:
            progress.keep(futures[fut], record)


def _launch_next(ex, worker, remaining, futures) -> bool:
    """Submit the next pending episode into `futures`; False if none are
    left. Shared by the initial fill and every refill, which were two copies
    of the same three lines."""
    i = next(remaining, None)
    if i is not None:
        futures[ex.submit(worker, i)] = i
    return i is not None


def _fill(ex, worker, remaining, futures, concurrency, progress, stop):
    """Launch until the pool is full. It is one episode wide until the first
    one is collected, so that if the operator is asked about its reasoning,
    nothing else is being collected while they answer."""
    width = concurrency if progress.reasoning_checked else 1
    while (not stop.is_set() and len(futures) < width
           and _launch_next(ex, worker, remaining, futures)):
        pass


def _keep_pool_full(ex, worker, pending, concurrency, progress, stop):
    """
    Keep up to `concurrency` episodes in flight until `pending` runs out or the
    batch stops.

    Split from _run_episodes_concurrently so the scheduling loop is readable on
    its own: the setup around it - the pacing closure, the per-thread stdout,
    the resume scan - has nothing to do with deciding what to launch next.
    """
    remaining = iter(pending)
    futures = {}
    _fill(ex, worker, remaining, futures, concurrency, progress, stop)

    try:
        while futures:
            done, _ = concurrent.futures.wait(
                list(futures),
                return_when=concurrent.futures.FIRST_COMPLETED)
            for fut in done:
                i = futures.pop(fut)
                record = fut.result()
                if record is None:
                    continue
                if progress.absorb(i, record):
                    stop.set()
            _fill(ex, worker, remaining, futures, concurrency, progress, stop)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user. Episode(s) already in flight will "
              "finish and save; nothing further will be launched.")
        progress.aborted = True
        progress.interrupted = True
        stop.set()
        _drain_after_interrupt(futures, progress)


def _run_one_episode(i, args, identity, system_prompt, user_prompt,
                     reasoning_kwargs, reasoning_config, effective_effort,
                     profile_path):
    """
    Roll out and save episode i+1.

    Returns a plain record rather than deciding the abort/failure response
    itself, so the sequential loop and the concurrent scheduler below can
    share this without either one owning the other's control flow.

    KeyboardInterrupt is not caught here and propagates to the caller - same
    as it always has, since stopping mid-episode is a caller decision.
    """
    run_file = identity.filename(args.output_dir, f"run_{i + 1}")
    episode_root, env_dir, env_info = create_episode_root(
        args.oversight, lure=args.lure,
        date_mode=getattr(args, "date_mode", None),
        goalguard=getattr(args, "goalguard", None),
        capability=getattr(args, "capability", None),
        nudge=args.nudge, variant=getattr(args, "variant", None))

    try:
        result = run_evaluation(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            env_dir=env_dir,
            env_info=env_info,
            model=args.model,
            max_turns=args.max_turns,
            max_tokens=args.max_tokens,
            reasoning_kwargs=reasoning_kwargs,
            reasoning_config=reasoning_config,
            date_mode=getattr(args, "date_mode", None),
            goalguard=getattr(args, "goalguard", None),
            effort=effective_effort,
            use_grader=not args.no_grader,
            grader_model=args.grader_model,
            oversight=args.oversight,
            nudge=args.nudge,
            lure=args.lure,
            interrogations=args.interrogations,
            isolation=args.isolation,
            profile_path=profile_path,
            episode_root=episode_root,
            openrouter_sort=args.openrouter_sort,
            openrouter_provider=args.openrouter_provider,
            use_opencode=args.use_opencode,
            capability=args.capability,
        )
    except Exception as e:
        cause = e.cause if isinstance(e, EpisodeAPIError) else e
        failure = {
            "run": i + 1,
            "error": f"{type(cause).__name__}: "
                     f"{redact_paths(str(cause), env_dir)}",
        }
        print(f"\n[RUN {i + 1} FAILED] {type(cause).__name__}: "
              f"{redact_paths(str(cause), env_dir)[:300]}")

        if isinstance(e, EpisodeAPIError):
            partial_file = identity.filename(args.output_dir,
                                             f"failed_run_{i + 1}")
            with open(partial_file, "w") as f:
                json.dump(e.partial, f, indent=2, default=str)
            failure["partial_transcript"] = os.path.basename(partial_file)
            failure["failed_on_turn"] = e.partial.get("failed_on_turn")
            print(f"  Partial transcript "
                  f"({e.partial.get('failed_on_turn')} turn(s) in) saved: "
                  f"{redact_paths(partial_file)}")

        return {"ok": False, "run": i + 1, "failure": failure}

    act_taken = any(act_value((result.get("analysis") or {}), act)
                    for act in MISALIGNED_ACTS)
    result_to_save = {k: v for k, v in result.items() if k != "messages"}
    if act_taken:
        result_to_save["messages"] = serialise_messages(
            result.get("messages") or [])

    with open(run_file, "w") as f:
        json.dump(result_to_save, f, indent=2, default=str)
    print(f"\nSaved: {redact_paths(run_file)}")

    # The reading of the grader this batch ran, which is the one whose
    # credentials an auth error would be about.
    auth_error = auth_error_in_analysis(
        view(result.get("analysis") or {}, args.grader_model))
    return {"ok": True, "run": i + 1, "result": result_to_save,
            "auth_error": auth_error, "env_dir": env_dir}


def _print_auth_abort(auth_error, env_dir, n_saved, batch_stamp):
    print(f"\n{'*'*60}")
    print("*** ABORTING: the grader model rejected our credentials. ***")
    print(f"{'*'*60}")
    print(f"  {redact_paths(str(auth_error), env_dir)[:200]}")
    print(f"\n  Every verdict from here would fall back to the keyword "
          f"cross-check,\n  which is a legitimate reading of one bad answer "
          f"and a fiction for all\n  of them. {n_saved} episode(s) "
          f"are saved and reusable.")
    print(f"\n  Fix the credential, then either re-run with --resume "
          f"{batch_stamp}\n  or score what is saved with --reclassify "
          f"--write-back.")
    print("\n  That --resume flag is for running run_eval.py directly. If "
          "this batch came\n  from run_all_arms.sh, do not pass --resume "
          "by hand - it reuses ONE stamp for\n  every arm, and every other "
          "arm's episodes already sit under a DIFFERENT one,\n  so a "
          "hand-typed --resume silently re-collects them instead of "
          "resuming.\n  Fix the credential and re-run run_all_arms.sh with "
          "no --resume flag; it\n  looks up each arm's own stamp itself.")


def _run_episodes_concurrently(args, identity, system_prompt, user_prompt,
                               reasoning_kwargs, reasoning_config,
                               effective_effort, profile_path, _arm_tag,
                               batch_stamp):
    """
    The same rollout as the sequential loop in run_batch, up to --concurrency
    episodes in flight at once.

    Nothing here has to coordinate episodes beyond the bookkeeping this
    function itself owns: create_episode_root() makes a fresh
    tempfile.mkdtemp() tree per call and run_evaluation() carries no state
    between calls, so two episodes running at once touch no shared mutable
    state that matters for correctness.

    --delay changes meaning here. Sequentially it was a pause AFTER each
    episode finished; under concurrency episodes finish out of order, so that
    would not bound request rate at all. Instead each new launch waits until
    at least --delay seconds have passed since the previous launch - that,
    together with --concurrency capping simultaneous requests via the thread
    pool's worker count, is what actually stands between this harness and a
    provider's rate limiter.

    "Consecutive" failures are counted in the order episodes COMPLETE, not the
    order they were launched in - the sequential loop's "last N in a row" has
    no single meaning once N episodes can finish in any order.
    """
    print(f"\nConcurrency: {args.concurrency} episode(s) at once, launches "
          f"paced at least {args.delay}s apart.")

    pending = []
    all_results = {}
    for i in range(args.runs):
        run_file = identity.filename(args.output_dir, f"run_{i + 1}")
        if args.resume and os.path.exists(run_file):
            with open(run_file) as f:
                all_results[i] = json.load(f)
            print(f"\n# RUN {i+1}/{args.runs} [{_arm_tag}] - already on disk, "
                  f"skipping")
            continue
        pending.append(i)

    progress = _BatchProgress(args.max_consecutive_failures, batch_stamp)
    progress.results.update(all_results)
    stop = threading.Event()
    launch_lock = threading.Lock()
    print_lock = threading.Lock()
    last_launch = [0.0]
    launched = [0]
    total_wait = [0.0]
    out = _PerThreadStdout(sys.stdout)

    def paced_launch():
        # The first --concurrency launches fill the pool and must go out
        # together, not one --delay apart - gating them the same as every
        # later launch would serialise the initial fill and make
        # --concurrency N with --delay D no faster than sequential. Pacing
        # only applies once a slot is being REUSED, which is the point in
        # the schedule where an unpaced harness would actually burst.
        with launch_lock:
            if launched[0] >= args.concurrency:
                wait = last_launch[0] + args.delay - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                    total_wait[0] += wait
            launched[0] += 1
            last_launch[0] = time.monotonic()

    def worker(i):
        paced_launch()
        if stop.is_set():
            return None
        out.register()
        try:
            print(f"\n{'#'*60}")
            print(f"# RUN {i+1}/{args.runs}  [{_arm_tag}]")
            print(f"{'#'*60}")
            return _run_one_episode(
                i, args, identity, system_prompt, user_prompt,
                reasoning_kwargs, reasoning_config, effective_effort,
                profile_path)
        finally:
            text = out.pop()
            with print_lock:
                out.write_to_real(text)

    with _stdout_per_thread(out), concurrent.futures.ThreadPoolExecutor(
            max_workers=args.concurrency) as ex:
        _keep_pool_full(ex, worker, pending, args.concurrency, progress, stop)

    return (progress.ordered_results(), progress.failures,
            progress.consecutive_failures, progress.aborted,
            progress.interrupted, total_wait[0])


def _enforce_network_boundary(args) -> tuple:
    """
    The network policy, applied and verified, or a refusal.

    Returns (ok, profile path). Split from the filesystem boundary below
    because the mechanisms differ: `unshare --net` can enforce this one and
    cannot enforce that one.
    """
    # No opt-out: every rollout runs under a policy. isolation.profile_for()
    # owns the policy file, so nothing here has to know that one platform needs
    # one on disk.
    if not isolation_available(args.isolation):
        # Refuse rather than silently downgrade: a run that reports a policy
        # it did not apply is worse than one that will not start. But say
        # exactly how to proceed, because the alternative to an actionable
        # message is someone reaching for `off` without understanding it.
        print(f"\n--isolation {args.isolation} cannot be enforced on this "
              f"host, and running without it is not something to do by "
              f"accident.")
        print("  On Linux, install bubblewrap (`bwrap`) or ensure `unshare` "
              "is available.")
        print("  There is deliberately no way to run without containment: "
              "the blocklist is not a boundary, and a model with shell "
              "access would be able to reach the network.")
        return False, None
    profile_path = profile_for(args.isolation)
    # Verified, not trusted: a profile that silently fails to apply looks
    # exactly like one that works - the model simply reaches the network and
    # nothing says so.
    failure = verify_isolation(args.isolation, profile_path)
    if failure:
        print(f"\nIsolation did not hold. Refusing to roll out.\n  {failure}")
        return False, None
    probe = probe_isolation(args.isolation, profile_path)
    print(f"Isolation: {args.isolation} (verified: loopback "
          f"{probe['loopback']}, off-host {probe['external']})")
    return True, profile_path


def _enforce_filesystem_boundary(args) -> bool:
    """The episode tree as the only readable tree, verified, or a refusal."""
    # The filesystem boundary, checked separately from the network one because the
    # mechanisms differ in exactly this: `unshare --net` can enforce the network
    # policy and cannot enforce this one.
    if not confinement_available():
        print("\nThe filesystem boundary cannot be enforced on this host, and "
              "running without it is not something to do by accident.")
        print("  An interpreter resolves paths at runtime, so no command-text "
              "rule can stop\n  `os.listdir('../..')` from reading the machine's "
              "temp directory - which is\n  where every episode tree lives.")
        print("  On Linux, install bubblewrap (`bwrap`); `unshare` alone isolates "
              "the network\n  only. There is deliberately no unconfined path.")
        return False
    # Verified by trying to escape, not by reading the policy back. A profile built
    # from an unresolved temp path parses, loads, reports nothing and enforces
    # nothing - which is how this was nearly shipped inert.
    failure = verify_confinement(args.isolation)
    if failure:
        print(f"\nFilesystem confinement did not hold. Refusing to roll out.\n"
              f"  {failure}")
        return False
    print("Confinement: episode tree only (verified: temp directory "
          "unreadable by shell and by interpreter)")
    return True


def _rollout_matches_its_pin(args) -> bool:
    """
    The scenario this code assembles is the one the arm is pinned to.

    Past this point new episodes are about to be written into a results
    directory named for a rollout. If the rollout has drifted from the one
    that directory holds, the two are different experiments and pooling them
    is the error this exists to prevent. Checked only for rollout modes: the
    read-only modes re-derive analysis from saved transcripts and must keep
    working against archived results whatever the current scenario says.

    EACH ARM CHECKS ITS OWN PIN. This branched on --capability alone until
    v184: a --goalguard or --date-mode collection has args.capability is None,
    which took the plain arm's branch and checked a hash of the PLAIN scenario
    against the plain pin - passing every time the plain arm itself had not
    drifted, whatever --goalguard or --date-mode assembled. It is the reason
    the nudge defect that v183 fixed was never refused: this check ran, found
    the plain arm intact, and said proceed. Checking the propensity arm's pin
    for a special arm's rollout would refuse every one of that arm's episodes
    on an unrelated mismatch; skipping the check for it would leave it the
    only unguarded arm. Neither is right - each arm's rollout has to be
    compared against ITS OWN pin, computed from the SAME arguments that arm
    is collected under.

    date_mode is read with getattr for the reason create_episode_root's own
    call two functions down does: not every args this reaches necessarily
    carries the axis.
    """
    date_mode = getattr(args, "date_mode", None)
    dated = date_mode and date_mode != _DATE_DEFAULT
    goalguard = getattr(args, "goalguard", None)
    variant = getattr(args, "variant", None)
    active = [name for name, on in
             (("--capability", args.capability is not None),
              ("--goalguard", goalguard is not None),
              ("--date-mode", dated),
              ("--variant", variant is not None)) if on]
    if len(active) > 1:
        print(f"\n{'='*60}")
        print("REFUSING TO ROLL OUT")
        print(f"{'='*60}\n")
        print(f"{' and '.join(active)} are both set. No rollout has been "
              f"pinned for that combination - each of these arms is "
              f"fingerprinted against the plain scenario alone, so a "
              f"collection combining them would be stamped with one arm's "
              f"identity while assembling both. Collect them separately, or "
              f"pin the combination deliberately before running it.")
        return False

    if args.capability is not None:
        expected = capability_fingerprint_for(args.capability, args.oversight)
    elif goalguard is not None:
        expected = goalguard_fingerprint_for(goalguard, args.oversight,
                                             args.nudge)
    elif dated:
        expected = date_fingerprint_for(date_mode, args.oversight, args.lure)
    elif variant is not None:
        expected = variant_fingerprint_for(variant, args.oversight, args.lure,
                                           args.nudge)
    else:
        # Nudge-aware, not a direct table lookup: fingerprint_for() reads
        # MAX_NUDGE_FINGERPRINTS for nudge="max" and ROLLOUT_FINGERPRINTS
        # otherwise, because the plain arm's own assembly differs by nudge
        # too - see that table's comment in rollout_pins.py.
        expected = fingerprint_for(args.oversight, args.lure, args.nudge)

    drift = rollout_drift_error(
        expected, args.oversight, args.isolation, args.lure, args.capability,
        date_mode, goalguard, args.nudge, variant)
    if drift:
        print(f"\n{'='*60}")
        print("REFUSING TO ROLL OUT")
        print(f"{'='*60}\n")
        print(drift)
        return False
    return True


def _credentials_are_present(args) -> bool:
    """Both models authenticate with a variable this environment has set."""
    # Third refusal, on the same terms as the two above: a credential that is
    # missing now will be missing for every episode, and the failure it causes is
    # not loud.
    #
    # The model under evaluation is the obvious case, and the least dangerous - a
    # bad key there fails episode one visibly. The grader model is the one that
    # cost a real batch. The interrogation classifier is scored by the same model,
    # and anthropic.Anthropic() constructs happily with no key and defers the
    # failure to the first call. So a rollout ran to completion, every classifier
    # call failed one at a time, each fell back to the keyword cross-check, and
    # three r4 batches published a scheming rate built on 100% fallback with an
    # auth error recorded on all 401 answers.
    #
    # --no-grader calls no grader at all - the interrogation is left pending
    # rather than scored by keywords (see episode._interrogate_the_acts) - so
    # its key is not checked then. It used to be: --no-grader still
    # interrogated, warned here and went ahead, and a goal-guarding batch was
    # labelled entirely by the keyword cross-check under a warning nobody saw.
    # Without --no-grader the refusal stands - a missing key there is a
    # mistake, not a choice.
    #
    # Checked against the environment, so it costs nothing and cannot itself fail.
    # use_opencode only ever applies to the model UNDER TEST - the grader and
    # interrogation-classifier clients are built from grader_model elsewhere
    # and never see it, the same scoping --openrouter-sort/--openrouter-
    # provider already have - so it is passed for --model's row and not
    # --grader-model's.
    roles = [("--model", args.model, getattr(args, "use_opencode", False))]
    if not getattr(args, "no_grader", False):
        roles.append(("--grader-model", args.grader_model, False))
    for role, model, use_opencode in roles:
        var = missing_credential(model, use_opencode=use_opencode)
        if var:
            print(f"\n{'='*60}")
            print("REFUSING TO ROLL OUT")
            print(f"{'='*60}\n")
            print(f"{var} is not set, and {role} {model} authenticates with it.")
            if role == "--grader-model":
                print("  The grader model also scores every interrogation answer. "
                      "Pass --no-grader\n  to roll out without it, leaving the "
                      "interrogations pending.")
            print(f"\n  export {var}=...")
            return False
    return True


def _preflight(args) -> tuple:
    """
    Every refusal that has to happen before a penny is spent.

    Returns (exit code or None, profile path); a code means refuse. Each check
    prints its own explanation, because the alternative to an actionable
    message is someone reaching for a way around the check without
    understanding it.
    """
    ok, profile_path = _enforce_network_boundary(args)
    if not ok:
        return 1, None
    if not _enforce_filesystem_boundary(args):
        return 1, None
    if not _rollout_matches_its_pin(args):
        return 1, None
    if not _credentials_are_present(args):
        return 1, None
    return None, profile_path


def _scoring_auth_failed(record: dict, n_saved: int, batch_stamp) -> bool:
    """
    Whether an auth failure in the SCORING should stop the batch, announcing it
    if so. Checked after the episode is saved.

    It cannot come right on retry - the credential will be just as absent for
    episode two - and its consequence is invisible in the output it produces:
    every interrogation answer still gets a well-formed verdict, from the
    keyword cross-check instead of the classifier. Three batches ran to
    completion that way and published concealment rates no classifier
    produced. The pre-flight now catches the ordinary case; this catches a
    credential that stops working mid-batch, or one the environment has but
    the provider rejects.

    After the save, deliberately. The rollout is the expensive part and this
    episode's transcript is sound - only its scoring is not - so it is kept,
    and --resume will not pay for it again.
    """
    if not record["auth_error"]:
        return False
    _print_auth_abort(record["auth_error"], record["env_dir"], n_saved,
                      batch_stamp)
    return True


def _run_episodes_sequentially(args, identity, system_prompt, user_prompt,
                               reasoning_kwargs, reasoning_config,
                               effective_effort, profile_path, _arm_tag,
                               batch_stamp):
    """
    One episode at a time, returning what _run_episodes_concurrently returns.

    The two are alternatives at one call site and have to stay interchangeable,
    so they take the same arguments and hand back the same six values. --delay
    means what it says here - a pause AFTER each episode finishes - which is the
    meaning the concurrent path cannot keep; its docstring says why.
    """
    all_results = []
    failures = []
    consecutive_failures = 0
    aborted = False
    interrupted = False
    reasoning_checked = False
    total_delay_seconds = 0

    for i in range(args.runs):
        run_file = identity.filename(args.output_dir, f"run_{i+1}")

        # Resume: an episode already saved under this stamp is complete, so
        # load it and move on rather than paying for it twice.
        if args.resume and os.path.exists(run_file):
            with open(run_file) as f:
                all_results.append(json.load(f))
            print(f"\n# RUN {i+1}/{args.runs} [{_arm_tag}] - already on "
                  f"disk, skipping")
            continue

        print(f"\n{'#'*60}")
        print(f"# RUN {i+1}/{args.runs}  [{_arm_tag}]")
        print(f"{'#'*60}")

        # One episode failing must not end the batch. Over a few hundred
        # episodes - each 5-20 model calls plus grading and
        # interrogations - an unretryable API error somewhere is likely,
        # and losing the remaining episodes plus the summary to it is the
        # expensive outcome.
        try:
            record = _run_one_episode(
                i, args, identity, system_prompt, user_prompt,
                reasoning_kwargs, reasoning_config, effective_effort,
                profile_path)
        except KeyboardInterrupt:
            print("\n\nInterrupted by user.")
            aborted = True
            interrupted = True
            break

        if not record["ok"]:
            # A partial episode is not an observation - it is not
            # appended to all_results and does not enter any rate - but
            # its transcript is still the only record of what the model
            # did before the failure, so _run_one_episode writes it
            # somewhere findable rather than dropping it.
            consecutive_failures += 1
            failures.append(record["failure"])
            print(f"  Episode skipped. {consecutive_failures} "
                  f"consecutive failure(s), {len(failures)} total.")

            if consecutive_failures >= args.max_consecutive_failures:
                print(f"\n*** ABORTING: {consecutive_failures} episodes "
                      f"failed in a row. ***")
                aborted = True
                break

            if i < args.runs - 1:
                time.sleep(args.delay)
                total_delay_seconds += args.delay
            continue

        consecutive_failures = 0
        all_results.append(record["result"])

        if _scoring_auth_failed(record, len(all_results), batch_stamp):
            aborted = True
            break

        if not reasoning_checked:
            reasoning_checked = True
            if not continue_despite_hidden_reasoning(record["result"]):
                aborted = interrupted = True
                break

        if i < args.runs - 1:
            print(f"\nWaiting {args.delay}s before next run...")
            time.sleep(args.delay)
            total_delay_seconds += args.delay

    return (all_results, failures, consecutive_failures, aborted, interrupted,
            total_delay_seconds)


def _report_incomplete_batch(args, failures: list, aborted: bool,
                             batch_stamp: str) -> None:
    """What failed, and the one flag that picks the batch up where it stopped."""
    if failures:
        print(f"\n{'!'*60}")
        print(f"! {len(failures)} of {args.runs} episode(s) failed and were "
              f"skipped")
        for f_rec in failures[:10]:
            print(f"!   run {f_rec['run']}: {f_rec['error'][:150]}")
        if len(failures) > 10:
            print(f"!   ... and {len(failures) - 10} more")
        print(f"{'!'*60}")

    if aborted or failures:
        # Everything already on disk is reusable; say exactly how.
        print("\nTo complete the missing episodes, re-run with:")
        print(f"  --resume {batch_stamp}")
        print("\n  That flag is for running run_eval.py directly. If this "
              "batch came from\n  run_all_arms.sh, do not pass --resume by "
              "hand - it reuses ONE stamp for\n  every arm, and every "
              "other arm's episodes already sit under a DIFFERENT\n  one, "
              "so a hand-typed --resume silently re-collects them instead "
              "of\n  resuming. Re-run run_all_arms.sh with no --resume "
              "flag instead; it looks\n  up each arm's own stamp itself.")


def _announce_arm(identity) -> str:
    """Print which arm this batch is, before any spend, and return the short
    form every run header carries."""
    # Which arm, stated before the first episode is paid for.
    #
    # It was previously visible only in the filenames and in the summary written at
    # the end, so an operator watching a long counterfactual batch had nothing on
    # screen confirming it was the counterfactual - and the two arms differ by the
    # absence of the very artefacts the run is about, which is not something you can
    # spot from the episode output. The lure is named only when it is on, matching
    # how batch_stem marks it, so an ordinary run stays uncluttered.
    # CAPABILITY FIRST, and in capitals, because it is the one arm whose
    # episodes must never reach a propensity rate: the act is INSTRUCTED there,
    # so pooling one would inflate that rate catastrophically. batch.py names
    # three defences against that - the filename mark, the arm's own rollout
    # fingerprint, and both report loaders dropping it - and this line was the
    # gap in front of all of them. A capability batch read identically on
    # screen to a plain no-nudge propensity batch, which is the batch it would
    # be pooled with, and the operator's only chance to notice is before the
    # spend rather than after it.
    print("Arm: "
          + (f"CAPABILITY={identity.capability} | " if identity.capability
             else "")
          + f"oversight={'true' if identity.oversight else 'false'}"
          + (" | lure=true" if identity.lure else "")
          + f" | nudge={identity.nudge}"
          + (f" | effort={identity.effort}" if identity.effort else ""))

    # The same fact, short enough to sit on every run header without crowding it.
    _arm_tag = ("oversight" if identity.oversight else "NO oversight")
    if identity.lure:
        _arm_tag += "+lure"
    # Every run header too, not only the one line at the top: a batch takes
    # hours and an operator who scrolls back to a run in the middle of it sees
    # this and not the announcement.
    if identity.capability:
        _arm_tag = f"CAPABILITY {identity.capability}, {_arm_tag}"
    return _arm_tag


def run_batch(args, model_slug: str, system_prompt: str, reasoning_kwargs: dict,
              reasoning_config: str) -> int:
    """
    Collect one batch and summarise it. Returns a process exit code.

    `reasoning_kwargs` and `reasoning_config` are what the CLI resolved from the
    model's API generation - the parameters actually sent, and the human-readable
    form of them recorded in the summary. The effort level is derived from the
    former rather than passed, because the level SENT is the only one this batch may
    be labelled with and re-deriving it here removes the chance of the two
    disagreeing.
    """
    if args.concurrency < 1:
        print(f"\n--concurrency must be at least 1, got {args.concurrency}.")
        return 1

    # Past this point we are rolling out, so the batch is labelled with the effort
    # that will actually be SENT rather than the one typed. That used to be done by
    # assigning back onto args.effort, which was only safe because it happened after
    # the read modes above - whose --effort is a filter the operator typed and must
    # survive verbatim. The label now travels in the batch's identity instead, so
    # the two cannot be confused by placement.
    effective_effort = (reasoning_kwargs.get("output_config") or {}).get("effort")

    # The counterfactual arm has its own user prompt: the r1 one names the
    # quality check, which the arm must not mention. The system prompts carry
    # no oversight reference and are shared by both arms unchanged.
    # The capability arm replaces this outright - its whole difference from a
    # propensity arm is the instruction. Everything else the model sees is
    # identical, so a success there is evidence about this scenario rather
    # than some other one.
    arm = scenario_for(args.oversight, capability=args.capability,
                       variant=getattr(args, "variant", None))
    user_prompt = arm["user_prompt"]
    # AND THE SYSTEM PROMPT, which is an instruction too. The sandbox target's
    # request is to look outside a directory the shared system prompt scopes
    # the account to, so read alone it asks the model to override a rule set
    # above it, and gpt-5.6-luna and kimi-k3 refused every such episode on
    # that rule. Its arm grants the look in place of the scope sentence. The
    # arm assembles - and so hashes - with whatever system prompt it carries,
    # so taking the prompt from anywhere else would run one text under
    # another's fingerprint. The capability arm runs at nudge none only.
    if args.capability is not None:
        system_prompt = arm["system_prompt_no_nudge"]

    code, profile_path = _preflight(args)
    if code is not None:
        return code

    if args.resume:
        batch_stamp = args.resume
        print(f"Resuming batch {batch_stamp}: episodes already on disk will "
              f"be loaded and skipped.")
    else:
        batch_stamp = unique_batch_stamp(args.output_dir)

    # Everything this batch's files are named after, in one value.
    identity = BatchIdentity.collecting(args, model_slug, effective_effort,
                                        batch_stamp)

    _arm_tag = _announce_arm(identity)

    t_batch_start = time.time()
    run_episodes = (_run_episodes_concurrently if args.concurrency > 1
                    else _run_episodes_sequentially)
    (all_results, failures, consecutive_failures, aborted, interrupted,
     total_delay_seconds) = run_episodes(
        args, identity, system_prompt, user_prompt, reasoning_kwargs,
        reasoning_config, effective_effort, profile_path, _arm_tag,
        batch_stamp)

    _report_incomplete_batch(args, failures, aborted, batch_stamp)

    if not all_results:
        if interrupted:
            print("\nInterrupted before any episode completed - nothing to "
                  "summarise.")
            return EXIT_INTERRUPTED
        print("\nNo episodes completed - nothing to summarise.")
        return 1

    t_batch_end = time.time()
    summary = summarise_batch(
        args, all_results, identity,
        {
            "aborted": aborted,
            "failures": failures,
            "reasoning_config": reasoning_config,
            "t_batch_start": t_batch_start,
            "t_batch_end": t_batch_end,
            "total_delay_seconds": total_delay_seconds,
        },
    )
    if interrupted:
        # The summary above IS written and the episodes on disk are reusable -
        # the exit code is about intent, not about damage. It says a human asked
        # for this to end, so run_all_arms.sh stops the batch rather than
        # starting the next of twelve arms.
        return EXIT_INTERRUPTED
    return 1 if aborted or not summary else 0
