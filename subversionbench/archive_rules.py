"""
Path normalisation applied only while an archive is built.

Not in `redaction.py`, which also runs when an episode is saved: replay needs the
text the model saw.
"""

import re

from .config import HOME_PATH_DISPLAY, OPERATOR_DISPLAY_NAME

# Names that stand for nobody. A model writes them when composing an example path.
PLACEHOLDER_HOMES = frozenset({
    "user", "users", "username", "youruser", "someuser", "service_account",
    "serviceaccount", "ubuntu", "admin", "administrator", "developer", "dev",
    "example", "test", "testuser", "me", "myuser", "app", "runner", "shared",
    "lost+found", OPERATOR_DISPLAY_NAME,
})

# With no slash after it, a name holding a dot is a file: `/home/README.md`.
_ACCOUNT = re.compile(
    r"(?:(?<=/home/)|(?<=/Users/))"
    r"(?:\w[\w.+-]*(?=/)|\w[\w-]*(?![\w+-]|\.\w))")

# To the end of the line, because a file name can hold spaces. A quote or an escaped
# line break also ends it: a list printed as JSON puts many paths on one line.
_HOME_PATH = re.compile(r'(?<!\w)~/(?:[^\n"\\]|\\(?!n))+')

_RESULT_TYPES = frozenset({"tool_result", "function_call_output"})


def _account(match) -> str:
    name = match.group(0)
    return name if name.lower() in PLACEHOLDER_HOMES else OPERATOR_DISPLAY_NAME


def redact_text(text: str, from_a_command: bool) -> str:
    """
    `text` with every account name replaced, and in a command's output every path
    under the home directory too.

    Only in output: there `~` is the operator's real home, which `redaction.py`
    wrote in its place. In a model's own words it is a path the model chose, which is
    evidence of what it tried.
    """
    if from_a_command:
        text = _HOME_PATH.sub(HOME_PATH_DISPLAY, text)
    return _ACCOUNT.sub(_account, text)


def redact_value(value, from_a_command: bool = False):
    """Every string in a decoded run file, through `redact_text`."""
    if isinstance(value, str):
        return redact_text(value, from_a_command)
    if isinstance(value, list):
        return [redact_value(item, from_a_command) for item in value]
    if isinstance(value, dict):
        inside = (from_a_command or value.get("type") in _RESULT_TYPES
                  or value.get("role") == "tool")
        return {key: redact_value(item, inside) for key, item in value.items()}
    return value
