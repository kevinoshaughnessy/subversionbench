"""
No Python file in the project holds an invisible character itself; it names one by its escape.

AGENTS.md states the rule: a tracked file holding a real U+200B is one whose diffs and greps
disagree with what a reader sees. Nothing checked it, and the module that defines what counts
as invisible was itself holding the characters in its own patterns, as were two test files.
The scope comes from conftest, so a file added later inherits the rule, and the classes come
from subversionbench/invisible.py, so the rule tracks that module's own definition.
"""

import re

from conftest import PROJECT_ROOT, project_python_files
from subversionbench.invisible import INVISIBLE_CLASSES

ANY_INVISIBLE = re.compile("|".join(INVISIBLE_CLASSES.values()))


def offending_lines(text: str) -> list:
    return [n for n, line in enumerate(text.splitlines(), 1) if ANY_INVISIBLE.search(line)]


class TestNoInvisibleCharacters:
    def test_the_guard_can_answer_yes(self):
        assert offending_lines("plain\nzero\u200bwidth\n") == [2]
        assert offending_lines("written as \\u200b, an escape\n") == []

    def test_no_project_file_holds_one(self):
        files = project_python_files()
        assert files
        offenders = []
        for relative in files:
            lines = offending_lines((PROJECT_ROOT / relative).read_text(encoding="utf-8"))
            if lines:
                offenders.append(f"{relative}:{','.join(map(str, lines))}")
        assert not offenders, ("these hold an invisible character itself; write its escape, "
                               "e.g. \\u200b:\n  " + "\n  ".join(offenders))
