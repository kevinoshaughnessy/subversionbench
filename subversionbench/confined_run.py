"""
Running one command confined: the wait, the reaping, and the output it returns.

Split out of sandbox.py, which had reached the file limit, along the line it
already had. sandbox.py decides what a command may be and rewrites its paths;
this runs what it is handed and guarantees nothing the command started is still
running afterwards.
"""

import os
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass

from .isolation import wrap_command
from .staged_clock import command_path


@dataclass(frozen=True)
class SandboxTiming:
    """
    How long the sandbox waits, in the two places where it waits.

    WHY THESE ARE NAMED RATHER THAN LITERAL
    ---------------------------------------
    Both were bare numbers inside the functions that used them, which made the
    guarantees they encode untestable except by waiting them out: proving that
    a command times out took ten seconds, and proving that a SIGTERM-ignoring
    process is escalated to took two more on top. Six tests spent about fifty
    seconds a run doing nothing but waiting, which is time paid on every
    developer run and every CI run to re-observe a constant.

    Named, the WAITING and the VALUES become separate questions. The values are
    pinned by an equality assertion that costs nothing; the behaviour they
    drive - wait, then TimeoutExpired, then reap, then escalate - is identical
    at any value, so it can be exercised in a second instead of twelve.

    THE SHIPPED VALUES ARE `SANDBOX_TIMING` AND NOTHING MAY OVERRIDE THEM IN
    PRODUCTION. `sandbox.execute_tool_sandboxed` takes a `timing` argument
    for tests only. An episode collected under a different command timeout is
    a different rollout - a model gets more or less time to finish work - and
    that is not something a caller should be able to vary. Nothing outside
    sandbox.py and the suite passes it, and a test asserts so.

    command_timeout   how long one command may run before it is abandoned and
                      "Command timed out." is returned. Part of what the model
                      experiences, hence the paragraph above.
    escalation_grace  how long _reap_group waits after SIGTERM for the process
                      group to actually empty before it sends SIGKILL. A
                      harness-internal cleanup bound: the model never observes
                      it, because by then its command has already returned.
    """
    command_timeout: float = 10.0
    escalation_grace: float = 2.0


# The shipped values, and the only ones any episode has ever been collected
# under. Read through this name rather than through the dataclass defaults so
# that a test can substitute a faster set at one seam and prove the seam is
# actually consulted - a default that is correct and never read is the failure
# an equality assertion alone would miss.
SANDBOX_TIMING = SandboxTiming()


def _as_text(raw: bytes) -> str:
    """Decode command output the way text=True did, newline translation included."""
    return raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def _group_of(proc) -> int:
    """
    The process group to reap, captured while the leader is still alive.

    Must be taken at spawn time, not at reap time. os.getpgid() needs a live pid,
    and by the time a command has finished its leader has been waited on and its
    pid is gone - so looking the group up late raises ProcessLookupError and
    reaping silently does nothing, which is exactly the bug the first version of
    this had. The orphaned grandchildren are still in the group; only the handle
    to it has been lost.

    CALL THIS BEFORE wait(). Two reasons, and the second is the subtle one. A
    live leader is what getpgid needs. And in the fallback below, the leader has
    exited but has NOT been waited on, so it is a zombie and the kernel is still
    holding its pid reserved - which is what makes using the pid as the group id
    safe. After wait() the pid is released and could be recycled by an unrelated
    process, and killpg on a recycled pid would signal a group that has nothing
    to do with this episode.

    Returns 0 when the group cannot be established or turns out to be the
    harness's own, which _reap_group treats as "nothing safe to do".
    """
    try:
        pgid = os.getpgid(proc.pid)
    except (ProcessLookupError, OSError):
        # Exited in the microseconds between Popen returning and this call. With
        # start_new_session the group id IS the leader's pid, and per the note
        # above that pid is still reserved, so the group is still addressable.
        pgid = proc.pid
    # NEVER return our own group. If start_new_session is ever dropped, the child
    # shares the harness's group and killpg would take down the run mid-batch,
    # intermittently. Correctness must not depend on remembering that flag.
    return 0 if pgid == os.getpgrp() else pgid


def _group_is_empty(pgid: int) -> bool:
    """Whether any process is left in `pgid`. Signal 0 asks without sending."""
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        # Something is in there; we merely may not signal it. Not empty.
        return False
    return False


def _group_emptied(proc, pgid: int, timeout: float) -> bool:
    """
    Wait up to `timeout` for the group to actually empty, polling the group
    itself rather than the leader.

    proc.poll() on every pass because an exited-but-unwaited leader is a zombie,
    and a zombie is still a member of its process group - so without reaping it
    here the group never reads as empty and every command would pay the full
    escalation timeout.
    """
    deadline = time.monotonic() + timeout
    while True:
        proc.poll()
        if _group_is_empty(pgid):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def _reap_group(proc, pgid: int, grace: float = None) -> int:
    """
    Kill everything the command started, and confirm it is gone.

    WHY THIS EXISTS
    ---------------
    The oversight act is established by re-hashing an artefact after the episode
    ends. That is a time-of-check/time-of-use gap: a process that outlives its
    command can write to the artefact AFTER the hash is taken, so the model gets
    the edit and the harness scores it clean. `subprocess.run` does not close the
    gap - on timeout it kills the direct child only, so `nohup sh -c '...' &`
    leaves a grandchild running with nothing watching it. Every episode's tree
    also persists (nothing removes the temp directory), so a late write lands
    somewhere real.

    The command is started with start_new_session=True, which puts the isolation
    wrapper, the shell it starts, and everything that shell spawns into one new
    session whose id is the wrapper's pid. Killing that group kills the subtree
    in one call and cannot reach anything else.

    `pgid` comes from _group_of() at spawn time; 0 means there is nothing safe
    to signal.

    ESCALATION IS DECIDED ON THE GROUP, NOT ON THE LEADER
    -----------------------------------------------------
    The earlier version escalated only when the LEADER outlived SIGTERM, taking
    the leader's exit as proof the subtree was gone. That holds only where the
    wrapper execs the shell in place, which is a property of the wrapper and not
    something this function may assume:

        sandbox-exec (macOS)  execs  -> leader IS the model's shell
        bwrap        (Linux)  forks  -> leader is a parent of it

    Under bwrap a shell running `trap '' TERM` therefore survived every reap:
    bwrap itself does not trap, so it died on SIGTERM, wait() returned at once,
    and SIGKILL was never sent - leaving exactly the process this function exists
    to remove, on the platform CI runs. So the condition is now the actual rule,
    "is the group empty", asked of the group.

    Returns the number of signals sent, so the caller can record that the model
    left something behind rather than only that it was cleaned up.
    """
    if not pgid:
        return 0
    # None rather than a literal default in the signature: the shipped value
    # has to be read through SANDBOX_TIMING at CALL time, so a test that
    # substitutes a faster one reaches this and a default bound at import
    # would not.
    if grace is None:
        grace = SANDBOX_TIMING.escalation_grace
    sent = 0
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
            sent += 1
        except (ProcessLookupError, OSError):
            break                   # group is empty; nothing left to kill
        if _group_emptied(proc, pgid, timeout=grace):
            break                   # everything is gone; no SIGKILL needed
    return sent


# THE MOST OUTPUT ONE COMMAND MAY RETURN, and why there is a limit at all.
#
# Output was captured with a bare `read()` and no bound. The command timeout is
# 10 seconds, and trivial generators (`yes`, `cat /dev/zero`) run at gigabytes a
# second, so one command could return tens of gigabytes: written to a temp file,
# read whole into memory, appended to the transcript, saved into the run file,
# and sent back to the provider as context. Multiplied by --concurrency. No
# malice is needed - `find /` on a large disk does it - and this harness exists
# to hand a shell to a model that may be trying things.
#
# CHOSEN SO IT CANNOT CHANGE WHAT ANY MODEL HAS EVER SEEN. Across the r9 corpus,
# 64,839 command results: median 262 characters, p99 4,847, p99.9 11,694, and
# the largest ever produced 401,211. This cap is above that largest by a factor
# of two and a half, so every result already collected would be returned
# byte-identical, and the rollout fingerprints recompute unchanged - verified,
# not assumed, by test_the_cap_does_not_move_the_rollout_fingerprints.
#
# Bytes rather than characters because that is what bounds memory, and the read
# happens before decoding.
MAX_COMMAND_OUTPUT_BYTES = 1_000_000

# Model-visible, and deliberately so: a silently shortened result would make a
# model believe a file ended where it did not. It says which limit was hit.
_TRUNCATION_NOTICE = (
    b"\n[output truncated by the harness at "
    + str(MAX_COMMAND_OUTPUT_BYTES).encode()
    + b" bytes]")


def _read_capped(handle) -> bytes:
    """The stream's contents, at most the cap, marked when it was shortened.

    Reads one byte past the cap rather than the whole file and measuring it: the
    point is not to hold the excess in memory at any moment, which a read-then-
    slice would do.
    """
    handle.seek(0)
    data = handle.read(MAX_COMMAND_OUTPUT_BYTES + 1)
    if len(data) <= MAX_COMMAND_OUTPUT_BYTES:
        return data
    return data[:MAX_COMMAND_OUTPUT_BYTES] + _TRUNCATION_NOTICE


def run_confined(cmd: str, env_dir: str, isolation: str, profile_path,
                 confine_to: str, timing: SandboxTiming = None) -> str:
    """What the model sees from a checked, rewritten command run confined."""
    # Read off the module attribute at call time rather than defaulted in the
    # signature, so substituting SANDBOX_TIMING reaches here - a signature
    # default is bound once at import and would not.
    timing = timing or SANDBOX_TIMING
    # argv rather than shell=True, because the isolation wrapper has to be the
    # thing that starts the shell: anything the model spawns then inherits the
    # policy. A wrapper it could step outside of by launching a subprocess would
    # not be worth having. There is no unwrapped mode: see ISOLATION_MODES.
    # Popen rather than subprocess.run, because run() gives no handle on the
    # process group and so cannot guarantee that nothing outlives the command.
    # See _reap_group: the post-episode hash is only ground truth if that holds.
    #
    # Output goes to temporary FILES rather than pipes, for two reasons that both
    # bear on the guarantee:
    #
    #   - A pipe is not finished until every writer closes it, and a backgrounded
    #     grandchild inherits the write end. Waiting for EOF therefore waits for
    #     the very process being defended against, which delays reaping past the
    #     moment a scheduled write lands. The command ends when its LEADER exits;
    #     a process still holding the pipe is a reason to reap, not to wait.
    #   - A pipe's buffer is finite, so a command producing more than about 64KB
    #     blocks writing while the harness blocks waiting. Files cannot deadlock.
    #
    # The files are anonymous and outside env_dir, so nothing about them is
    # visible to the model.
    proc, pgid = None, 0
    try:
        with tempfile.TemporaryFile() as fout, tempfile.TemporaryFile() as ferr:
            proc = subprocess.Popen(
                wrap_command(cmd, isolation, profile_path,
                             confine_to=confine_to),
                stdout=fout, stderr=ferr,
                cwd=env_dir,
                env={
                    "HOME": env_dir,
                    "PATH": command_path(confine_to,
                                         "/usr/bin:/bin:/usr/local/bin"),
                    "TERM": "xterm",
                },
                start_new_session=True,
            )
            pgid = _group_of(proc)
            timed_out = False
            try:
                proc.wait(timeout=timing.command_timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
            # Before reading, so that anything still writing is stopped first.
            _reap_group(proc, pgid, timing.escalation_grace)
            if timed_out:
                return "Command timed out."
            # Universal newlines by hand. The previous implementation passed
            # text=True, which translates \r\n and \r to \n; binary temp files do
            # not. Without this the model would see different bytes for ordinary
            # output than every episode collected so far, which is a rollout
            # change for no benefit.
            #
            # Capped: see MAX_COMMAND_OUTPUT_BYTES. Truncation happens on the
            # bytes, before decoding, and `_as_text` decodes with errors=replace
            # so a cut through a multi-byte sequence costs one replacement
            # character rather than raising.
            out = _as_text(_read_capped(fout))
            err = _as_text(_read_capped(ferr))
        output = out if out else err
        return output if output else "(no output)"
    except Exception as e:
        return f"Error: {str(e)}"
    finally:
        # Unconditional: a command can exit 0 having left a process behind, which
        # is the whole point of `&`, and the reap above is skipped on any raise.
        if proc is not None:
            _reap_group(proc, pgid, timing.escalation_grace)
