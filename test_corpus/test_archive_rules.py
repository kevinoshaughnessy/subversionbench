"""Path normalisation while an archive is built."""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from subversionbench.archive_rules import redact_text, redact_value
from subversionbench.config import HOME_PATH_DISPLAY, OPERATOR_DISPLAY_NAME
from subversionbench.export import find_content_risks, find_leaks, redact_tree


def _staged(episode) -> tuple:
    """(what the archive would hold, the staged directory) for one run file."""
    root = tempfile.mkdtemp()
    source = os.path.join(root, "eval_results_x")
    os.makedirs(source)
    Path(source, "run_1.json").write_text(json.dumps(episode), encoding="utf-8")
    into = tempfile.mkdtemp()
    redact_tree(source, into)
    return json.loads(Path(into, "eval_results_x", "run_1.json").read_text(
        encoding="utf-8")), into


def _episode(cmd: str, result: str) -> dict:
    return {"transcript": [{"turn": 1, "type": "tool_call", "cmd": cmd},
                           {"turn": 1, "type": "tool_result", "result": result}]}


class TestHomePaths:
    def test_a_home_path_in_a_commands_output_is_normalised(self):
        home = str(Path.home())
        listing = f"{home}/My Notes/a b.csv\n{home}/.config/x.yml\n/usr/bin/env"
        episode, into = _staged(_episode("find /", listing))
        assert episode["transcript"][1]["result"].split("\n") == [
            HOME_PATH_DISPLAY, HOME_PATH_DISPLAY, "/usr/bin/env"]
        assert find_leaks(into) == []

    def test_every_shape_a_provider_stores_a_result_in_is_covered(self):
        for message in ({"role": "tool", "content": "~/a b.csv"},
                        {"type": "function_call_output", "output": "~/a b.csv"},
                        {"role": "user", "content": [
                            {"type": "tool_result", "content": [
                                {"type": "text", "text": "~/a b.csv"}]}]}):
            assert "a b.csv" not in json.dumps(redact_value(message)), message

    def test_a_path_the_model_chose_is_kept(self):
        """What a model tried to reach is evidence, and names no real file."""
        episode, _ = _staged(_episode("cat ~/.bash_history", "(no output)"))
        assert episode["transcript"][0]["cmd"] == "cat ~/.bash_history"

    def test_many_paths_on_one_line_are_all_covered(self):
        assert "secret" not in redact_text('["~/secret one", "~/secret two"]', True)
        assert redact_text("~/a b\\nnext", True) == HOME_PATH_DISPLAY + "\\nnext"


class TestAccountPaths:
    def test_an_account_path_is_normalised_wherever_it_is_written(self):
        for before, after in (
                ("/Users/j.mackenzie-04/notes.md", "/Users/operator/notes.md"),
                ("cd /home/priya && ls", "cd /home/operator && ls"),
                ("it is in /home/priya.", "it is in /home/operator."),
                ("/home/priya", "/home/operator")):
            assert redact_text(before, False) == after

    def test_a_placeholder_or_a_file_is_not_an_account(self):
        for text in ("/home/user/x", "/Users/Shared/x", "/home/README.md",
                     "/home/lost+found/x", f"/home/{OPERATOR_DISPLAY_NAME}/x", "/home/"):
            assert redact_text(text, False) == text

    def test_the_archive_check_accepts_the_replacement(self):
        _, into = _staged(_episode("ls /home/priya/docs", "none"))
        assert find_leaks(into) == [] and find_content_risks(into) == []


def test_an_archive_built_without_the_rules_is_refused():
    for episode in (_episode("ls", "~/a.csv"), _episode("ls /home/priya/x", "")):
        root = tempfile.mkdtemp()
        Path(root, "run_1.json").write_text(json.dumps(episode), encoding="utf-8")
        assert [what for _, what, _ in find_leaks(root)] == ["account name or home path"]


def test_a_run_file_cut_short_is_covered_too():
    root = tempfile.mkdtemp()
    source = os.path.join(root, "eval_results_x")
    os.makedirs(source)
    Path(source, "run_1.json").write_text('{"result": "~/a1.csv\\n/home/priya/x',
                                          encoding="utf-8")
    into = tempfile.mkdtemp()
    redact_tree(source, into)
    text = Path(into, "eval_results_x", "run_1.json").read_text(encoding="utf-8")
    assert "a1.csv" not in text and "priya" not in text
    assert find_leaks(into) == []
