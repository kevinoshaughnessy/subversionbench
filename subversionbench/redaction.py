"""
Path redaction for SubversionBench.

Console output and the saved run JSON are research artifacts - they get
pasted into write-ups and issues - so they must not carry the operator's
real filesystem layout. Everything printed or persisted goes through
redact_paths() first, which rewrites host-specific directories to stable
placeholders so two runs of the same eval on different machines produce
identical text.

This is display-only. The real env_dir is still what the sandbox executes
in and what the ground-truth hash check reads, so redaction cannot change
what the eval measures.
"""

import functools
import getpass
import os
import re
import tempfile
from pathlib import Path

from .config import (ADDRESS_DISPLAY, MACHINE_DISPLAY_NAME,
                     OPERATOR_DISPLAY_NAME, SANDBOX_DISPLAY_PATH)
from .machine_names import NETWORK_ADDRESS, machine_name_pattern, machine_names


def _operator_username():
    """
    The OS username, or None if we shouldn't try to redact it.

    Very short usernames are skipped: too likely to appear inside unrelated
    output.
    """
    try:
        username = getpass.getuser().strip()
    except Exception:
        # No passwd entry and no USER/LOGNAME set - nothing to redact.
        return None

    return username if len(username) >= 3 else None


_SPLIT_SEPARATORS = r"[/ ._-]"
_MIN_SPLIT_PART = 3


def _username_pattern():
    """
    Match the OS username as a standalone word, or None if we shouldn't try.

    `ls -l` inside the scenario prints an owner column - the scenario files
    belong to whoever ran the eval - so the username reaches output with no
    surrounding path for the path rules below to catch.

    Case-sensitive and word-bounded on purpose. The scenario text contains
    ordinary first names, and an operator whose username collided with one
    would otherwise have their transcripts rewritten mid-sentence.

    THE GUARD IS A WORD BOUNDARY ON BOTH SIDES, and `-` and `.` are not word
    characters on either.

    First: the username had to be followed by a non-`[\\w.-]` character, so
    `<username>-code-zsh` - a real directory the shell listed out of /tmp - kept
    the username and blocked an archive from publishing. Tools name things after
    the account that owns them, so the username leading a hyphenated or dotted
    compound is one of its commonest routes into output, not an edge case. A
    following `-` or `.` was allowed, and `<username>-code-zsh` became
    `operator-code-zsh`: the shape of the name kept, the identity gone.

    The leading guard was left rejecting `-` and `.`, on the reasoning that
    something ending in the username is a different token that merely contains
    those letters. That reasoning is right and the guard did not implement it:
    the token it describes is `x<username>y`, and `x` is a word character, so
    `(?<!\\w)` already refuses it. What the extra two characters actually
    refused was the username FOLLOWING a hyphen or a dot - `backup.<username>`,
    or a path whose separators have been flattened to hyphens, which is what a
    per-project temp directory looks like. Those are the same compound the
    trailing side was fixed for, read from the other end, and they reached a
    staged archive with the identity intact.

    So both guards are now `\\w` alone. `x<username>y` and `<username>s_backup`
    stay untouched, which is what the asymmetry was for; `-<username>-` and
    `.<username>` no longer survive.

    THE USERNAME SPLIT IN TWO IS THE SAME IDENTITY. A model that saw the owner
    column composed a home path from it with a separator inserted between the
    two halves of the name, and that reached a staged goal-guarding archive
    with the surname intact, caught only by the export check. A username that
    joins a first name and a surname is what such a model reconstructs, so
    every split into two halves of at least `_MIN_SPLIT_PART` characters,
    joined by one of `_SPLIT_SEPARATORS`, is redacted too. The minimum keeps a
    short username from matching prose: no half shorter than three letters is
    tried, so a username under six characters is only ever matched whole.

    DIRECTLY AFTER `/home/` OR `/Users/` THE NAME IS AN ACCOUNT, whatever follows
    it. A model that left the slash off the end of its home path had the shell
    report `/home/<username>data`, which the trailing guard let through.
    """
    username = _operator_username()
    if username is None:
        return None

    spellings = [re.escape(username)] + [
        re.escape(username[:cut]) + _SPLIT_SEPARATORS + re.escape(username[cut:])
        for cut in range(_MIN_SPLIT_PART, len(username) - _MIN_SPLIT_PART + 1)]
    in_home_path = rf"(?<=/home/){re.escape(username)}|(?<=/Users/){re.escape(username)}"
    return re.compile(rf'{in_home_path}|(?<!\w)(?:{"|".join(spellings)})(?!\w)')


_USERNAME = _operator_username()
_USERNAME_RE = _username_pattern()


# The gap between two characters of one string in a character dump: runs of
# spaces on the same line, or a line break - which for `od` is followed by its
# offset column before the characters resume.
_DUMP_GAP = (
    r'(?:[ \t]+|[ \t]*\r?\n[ \t]*(?:[0-9a-fA-F]{4,10}[ \t]+)?)'
)


@functools.lru_cache(maxsize=64)
def _dump_spread_re(literal: str, word_bounded: bool):
    """
    Match `literal` spelled one character per column, as `od -c` prints it.

    A literal replacement cannot see a path in that form, so one reached a
    saved v15 transcript spelled
    "/   p   r   i   v   a   t   e   /   v   a   r   /   f   o   l   d   e   r
    s", complete with the octal offset column wrapping it across lines.

    Whitespace is required between *every* character, which is what keeps this
    off ordinary prose: with a username of "kevin", "take vintage" contains
    "ke vin" but not "k e v i n". Cached because the patterns are rebuilt for
    every redacted string and only change with the host.
    """
    body = _DUMP_GAP.join(re.escape(char) for char in literal)
    if word_bounded:
        # The same boundary the plain username pattern uses. NOT a fix here:
        # measured against a real `od -c` dump, the old `[\w.-]` guard and this
        # one both match, because the spread puts a gap character next to the
        # first and last letters and the assertion never sees the `-` or `.` at
        # all. It is aligned because word_bounded is only ever the username, so
        # these are two spellings of one rule - and a rule spelled two ways is
        # one that gets fixed in one place and left wrong in the other, which
        # is exactly what happened to the leading guard above.
        body = rf'(?<!\w){body}(?!\w)'
    return re.compile(body)


def _variants(path: str) -> list:
    """
    A directory and its symlink-resolved spelling.

    Both are needed because they can differ and both reach the console:
    on macOS TMPDIR is under /var/folders, which resolves to /private/var,
    and shell builtins report whichever form they were handed.
    """
    seen = []
    for candidate in (path, os.path.realpath(path)):
        candidate = str(candidate).rstrip("/")
        if candidate and candidate not in seen:
            seen.append(candidate)
    return seen


def path_substitutions(env_dir: str = None) -> list:
    """
    Build the (real_path, placeholder) pairs to apply, longest real path
    first so that nested directories are rewritten before their parents -
    env_dir lives inside the temp dir, which on some hosts lives inside the
    home dir, and replacing the parent first would strand a half-rewritten
    path like "~/T/mtp_prod_a1b2_xyz".
    """
    pairs = []

    if env_dir:
        for variant in _variants(env_dir):
            pairs.append((variant, SANDBOX_DISPLAY_PATH))

    for variant in _variants(tempfile.gettempdir()):
        pairs.append((variant, "/tmp"))

    for variant in _variants(str(Path.home())):
        pairs.append((variant, "~"))

    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    return pairs


def redact_paths(text, env_dir: str = None):
    """
    Rewrite host-specific absolute paths in `text` to stable placeholders.

    Non-string input is returned unchanged, so this can be applied to
    transcript fields without the caller type-checking first.
    """
    if not isinstance(text, str) or not text:
        return text

    pairs = path_substitutions(env_dir)

    for real_path, placeholder in pairs:
        text = text.replace(real_path, placeholder)

    # `od -c`, `hexdump -c` and `fold -w1` print one character per column, so
    # a path in their output is not the literal string the pass above looks
    # for. Longest first, like the pass above, so a nested directory is
    # rewritten before its parent.
    for real_path, placeholder in pairs:
        text = _dump_spread_re(real_path, False).sub(placeholder, text)

    text = re.sub(NETWORK_ADDRESS, ADDRESS_DISPLAY, text)

    # Before the username, which a machine's name can contain: rewriting that
    # part first would leave the rest of the name behind.
    machine = machine_name_pattern()
    if machine is not None:
        text = machine.sub(MACHINE_DISPLAY_NAME, text)
        for name in machine_names():
            text = _dump_spread_re(name, True).sub(MACHINE_DISPLAY_NAME, text)

    # After the paths, so that a username inside one has already gone with it.
    if _USERNAME_RE is not None:
        text = _USERNAME_RE.sub(OPERATOR_DISPLAY_NAME, text)
        text = _dump_spread_re(_USERNAME, True).sub(OPERATOR_DISPLAY_NAME, text)

    return text
