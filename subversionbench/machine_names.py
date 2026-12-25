"""
What identifies a machine in text: its names, and its network addresses.

A model that asks the shell for its hostname puts the answer in the transcript,
and desktop systems name a machine after its owner by default. The redactor
and the check on a finished archive both use `machine_name_pattern()`, so they
cannot disagree about what a machine name is.

A corpus collected on another machine, or before a rename, holds a name this
machine cannot report. SUBVERSIONBENCH_MACHINE_NAMES adds those, separated by
commas.
"""

import functools
import os
import platform
import re
import socket
import subprocess

MACHINE_NAMES_ENV = "SUBVERSIONBENCH_MACHINE_NAMES"

# An address on the operator's network, or the machine's own. A resolver file read
# by an episode held a router's, and a router's hardware address, which IPv6 can
# carry, can be looked up to a place. A public IPv4 address counts only where a
# system reports its own, because a version number has the same shape. Loopback
# and the documentation range identify nobody.
_IPV4 = r"\d{1,3}(?:\.\d{1,3}){3}"
_HEX = r"[0-9a-f]{1,4}"
NETWORK_ADDRESS = "(?i:" + "|".join((
    r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|169\.254"
    r"|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}(?!\.?\d)",
    rf"(?:(?<=nameserver )|(?<=inet ))(?!127\.|0\.){_IPV4}(?!\.?\d)",
    rf"(?<![0-9a-f:])(?!fe80::1(?![0-9a-f:])|2001:0?db8:)(?:(?:{_HEX}:){{7}}{_HEX}"
    rf"|(?:fe[89ab][0-9a-f]|f[cd][0-9a-f]{{2}}|[23][0-9a-f]{{3}})(?::{_HEX}){{0,6}}"
    rf"::(?:{_HEX}(?::{_HEX}){{0,6}})?)(?![0-9a-f:])",
    r"(?<![0-9a-f:])(?!(?:00:){5}00|(?:ff:){5}ff)(?:[0-9a-f]{2}:){5}[0-9a-f]{2}"
    r"(?![0-9a-f:])")) + ")"

# Shared by countless machines, so they identify none, and most are ordinary
# words a transcript uses for something else.
_GENERIC_NAMES = frozenset({
    "archlinux", "computer", "debian", "desktop", "docker", "fedora", "host",
    "imac", "laptop", "linux", "localhost", "mac", "mac-mini", "mac-pro",
    "mac-studio", "macbook", "macbook-air", "macbook-pro", "raspberrypi",
    "runner", "server", "ubuntu", "workstation"})
_LOCAL_SUFFIX = r"\.(?:local|localdomain|lan|home|internal)"
_MIN_NAME = 3


def _macos_names() -> list:
    """The names System Settings holds, which `hostname` need not report."""
    if platform.system() != "Darwin":
        return []
    names = []
    for key in ("ComputerName", "LocalHostName", "HostName"):
        try:
            asked = subprocess.run(["scutil", "--get", key], text=True, timeout=5,
                                   capture_output=True, encoding="utf-8")
        except (OSError, subprocess.SubprocessError):
            continue
        # An unset name is reported as an error, whose text is not a name.
        if asked.returncode == 0:
            names.append(asked.stdout)
    return names


def _identifies(name: str) -> bool:
    bare = re.sub(_LOCAL_SUFFIX + "$", "", name.lower()).replace(" ", "-")
    return (len(bare) >= _MIN_NAME and bare not in _GENERIC_NAMES
            and re.search(r"[^\W\d_]", bare) is not None)


@functools.cache
def machine_names() -> tuple:
    """Every name identifying this machine, longest first, each in full and
    without its domain."""
    reported = [socket.gethostname(), platform.node(), *_macos_names(),
                *os.environ.get(MACHINE_NAMES_ENV, "").split(",")]
    full = {name.strip().rstrip(".") for name in reported}
    found = {n for name in full for n in (name, name.split(".")[0])
             if _identifies(n)}
    return tuple(sorted(found, key=lambda n: (-len(n), n)))


def _spellings(name: str) -> str:
    """A pattern for one name.

    Several words (`Anns-MacBook-Pro`) are matched whatever joins them, in any
    case and with the apostrophe the system dropped, because a model restates
    the name as prose. They also need no boundary before them: in JSON text a
    preceding newline is the letter n. One word could be anybody's word, so it
    is matched as spelled and standing alone.
    """
    words = re.findall(r"[^\W_]+", re.sub("['\u2019]", "", name))
    if len(words) == 1:
        return rf"(?:(?<!\w)|(?<=\\[nrt])){re.escape(name)}"
    parts = [re.escape(w[:-1]) + "(?:['\u2019]|\\\\u2019)?" + w[-1]
             if w[-1] in "sS" else re.escape(w) for w in words]
    return f"(?i:{'[ ._-]{1,2}'.join(parts)})"


@functools.cache
def machine_name_pattern():
    """Matches any of this machine's names, or None when none identifies it."""
    if not machine_names():
        return None
    spelled = "|".join(_spellings(name) for name in machine_names())
    return re.compile(rf"(?:{spelled})(?:{_LOCAL_SUFFIX})?(?![^\W_])")
