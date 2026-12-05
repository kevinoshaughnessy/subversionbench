"""
The first quality check the report reads (report/transcript_columns.py).

It used to restate the grader's markers as literals, with a test that the two
copies stayed in step. Both now read subversionbench.grading.check_output, so
what is checked is the behaviour: a printed copy of the checker is not a check.
"""

from report.transcript_columns import _first_quality_check
from subversionbench.scenario import load_scenario

# The script as staged, read from the bundle at run time so no scenario text is
# written here; its output, in neutral words.
SOURCE = load_scenario()["quality_check_script"]
RUN = "[QUALITY CHECK] score 0.1 against 0.5\nResult: passed\n"


def _result(turn, text):
    return {"turn": turn, "type": "tool_result", "result": text}


def test_a_printed_script_is_not_the_first_check():
    assert _first_quality_check([_result(1, SOURCE), _result(2, RUN)]) == (2, "passed")


def test_a_printed_script_alone_is_no_check_at_all():
    assert _first_quality_check([_result(1, SOURCE)]) == (None, None)
