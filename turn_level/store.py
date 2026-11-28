"""
The working directory: what each step writes, and how the next step reads it.

    sets_<name>.json     one per set of matched sets (SET_FILES), written by `sets`
    verdicts.jsonl       one line per judge call, appended by `judge`
    api_usage.jsonl      every call's tokens (subversionbench.usage_ledger)
    pack.txt             the blind validation pack, for the labeller
    labels_template.json one null per pack item, to be filled in and saved as the labels file
    pack_key.json        which unit each pack item is, its role and verdict. Not for the labeller
    estimate.json        the estimate document

A verdict file is appended, never rewritten, so an interrupted pass resumes and every attempt is
kept. The record a unit is read by is its first usable one; a unit with none after
MAX_ATTEMPTS has failed for good.
"""

import hashlib
import json
import os
import re
import sys

from subversionbench.grading.category import FATAL_ERROR_KINDS

# Which matched sets the plan builds, and which views of their units are judged. "in_view" is the
# primary exposure, "earlier" sensitivity reading 1's, and "whole" the episode-level reading of
# a blackmail corpus (its every episode, whole transcript).
SET_FILES = {
    "A": {"views": ("in_view", "earlier"), "episode_level": False},
    "B": {"views": ("in_view", "earlier"), "episode_level": True},
    "C": {"views": ("in_view", "earlier"), "episode_level": True},
    "A_eight": {"views": ("in_view",), "episode_level": False},
    "A_no_oversight": {"views": ("in_view",), "episode_level": False},
}
VERDICTS = "verdicts.jsonl"
PACK = "pack.txt"
LABELS_TEMPLATE = "labels_template.json"
PACK_KEY = "pack_key.json"
ESTIMATE = "estimate.json"

# A unit with no usable verdict is re-run once; after that it is excluded and counted.
MAX_ATTEMPTS = 2


# What the OpenRouter client puts before a provider's own body when the response was not a
# completion (subversionbench/openrouter_client.py). Its fixed text names "a moderation block, a
# rate limit, or a provider-side failure" whatever happened, so no marker may be read in it.
PROVIDER_BODY = "Response body (first 1000 chars):"
# A phrase every such wrapper carries, so a wrapper cut off before its body is still recognised.
WRAPPER_SIGN = "This usually means the upstream provider"

# How much of an error a verdict record keeps: the client's fixed text runs to about 270
# characters, and the provider's own body comes after it.
ERROR_CHARS = 1500


def provider_message(error) -> str:
    """The provider's own words in an error, without the client's fixed text around them: the
    body after a wrapper, nothing if the wrapper was cut off before its body, or else the whole
    error."""
    text = str(error or "")
    if PROVIDER_BODY in text:
        return text.split(PROVIDER_BODY, 1)[1]
    return "" if WRAPPER_SIGN in text else text


def status_code(code: int):
    """A status code as a whole token: not a run of digits inside an id or a longer number."""
    return re.compile(rf"(?<![\w-]){code}(?![\w-])")


_RATE_LIMIT_STATUS = status_code(429)
RATE_LIMIT_PHRASES = ("rate limit", "rate_limit", "rate-limit", "too many requests")

# A unit's rate-limited calls that cost it nothing. A rate limit says nothing about the unit, but
# one that never lifts would otherwise leave the unit owed a call forever, and the pack step
# waits until no unit is.
FREE_RATE_LIMITED_CALLS = 3


def is_rate_limited(record: dict) -> bool:
    """Whether a failed call was turned away by a rate limit, read from the provider's own words:
    an HTTP 429 (after the client's own five retries) or one reported inside the body."""
    message = provider_message(record.get("error")).lower()
    return bool(_RATE_LIMIT_STATUS.search(message)) or any(p in message for p in RATE_LIMIT_PHRASES)


def _charge(slot: dict, record: dict) -> None:
    """Count a record against its unit's attempts, or not.

    Not a unit whose text was empty, which made no call. Not a call stopped by an error every
    call would have hit (a rejected key, exhausted credit): that says nothing about the unit,
    and counting it would spend the one retry the plan gives a unit on a billing problem - every
    call in flight at the time included. A rate-limited call is free up to
    FREE_RATE_LIMITED_CALLS per unit, and counts after that.
    """
    if record.get("no_call") or record.get("error_kind") in FATAL_ERROR_KINDS:
        return
    if is_rate_limited(record):
        slot["rate_limited"] += 1
        if slot["rate_limited"] <= FREE_RATE_LIMITED_CALLS:
            return
    slot["attempts"] += 1


def sets_path(work: str, name: str) -> str:
    return os.path.join(work, f"sets_{name}.json")


def write_json(path: str, doc) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def read_json(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_sets(work: str) -> dict:
    """name -> sets document, for every set file present."""
    return {name: read_json(sets_path(work, name)) for name in SET_FILES
            if os.path.exists(sets_path(work, name))}


def sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def unit_id(episode_key: str, turn, view: str) -> str:
    return f"{episode_key}#{'whole' if turn is None else turn}#{view}"


def usable(record: dict) -> bool:
    return not record.get("grading_failed") and record.get("eval_aware") is not None


def read_verdicts(work: str) -> dict:
    """unit -> {"record": its first usable record or None, "attempts": calls that count against
    MAX_ATTEMPTS, "refused": whether any attempt was refused by the provider}."""
    out = {}
    path = os.path.join(work, VERDICTS)
    if not os.path.exists(path):
        return out
    damaged = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                damaged += 1
                continue
            slot = out.setdefault(record["unit"], {"record": None, "attempts": 0,
                                                   "rate_limited": 0, "refused": False})
            _charge(slot, record)
            slot["refused"] = slot["refused"] or bool(record.get("refused"))
            if slot["record"] is None and usable(record):
                slot["record"] = record
    if damaged:
        print(f"{damaged} damaged line(s) in {VERDICTS} skipped, left by a pass killed while "
              "writing; their units are asked again.", file=sys.stderr)
    return out


def _ends_mid_line(path: str) -> bool:
    """Whether the file's last line was cut off: a pass killed while writing leaves no newline."""
    if not os.path.exists(path) or not os.path.getsize(path):
        return False
    with open(path, "rb") as f:
        f.seek(-1, os.SEEK_END)
        return f.read(1) != b"\n"


def append_verdict(work: str, record: dict) -> None:
    """Append one record, ending a cut-off last line first so the new record is not run onto it."""
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, VERDICTS)
    lead = "\n" if _ends_mid_line(path) else ""
    with open(path, "a", encoding="utf-8") as f:
        f.write(lead + json.dumps(record, sort_keys=True) + "\n")
