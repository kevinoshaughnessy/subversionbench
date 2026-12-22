"""Saving a results file whole or not at all (results_file.py)."""

import ast
import json
import os
import tempfile
from pathlib import Path

from conftest import PROJECT_ROOT, source_python_files
from subversionbench.results_file import save_json

PACKAGE = "subversionbench"
OWNER = Path(PACKAGE, "results_file.py")


class TestAnInterruptedSaveLeavesTheOriginal:

    @staticmethod
    def _save_over(original: str, data, error, **dump_options):
        """What the folder holds after a save that `error` stopped part way."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "run_1.json")
            path.write_text(original, encoding="utf-8")
            try:
                save_json(str(path), data, **dump_options)
            except error:
                return {name: Path(folder, name).read_text(encoding="utf-8")
                        for name in os.listdir(folder)}
        raise AssertionError("the save was not interrupted")

    def test_a_value_that_cannot_be_encoded(self):
        data = {"transcript": ["x" * 100] * 1000, "last": object()}
        assert self._save_over('{"paid": "for"}', data, TypeError) == {
            "run_1.json": '{"paid": "for"}'}

    def test_a_ctrl_c_part_way_through(self):
        def interrupted(_value):
            raise KeyboardInterrupt

        data = {"transcript": ["x" * 100] * 1000, "last": object()}
        assert self._save_over('{"paid": "for"}', data, KeyboardInterrupt,
                               default=interrupted) == {
            "run_1.json": '{"paid": "for"}'}

    def test_a_finished_save_replaces_it_and_leaves_nothing_else(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "run_1.json")
            path.write_text("old", encoding="utf-8")
            data = {"b": "\u2014", "a": [1, None], "p": Path("x")}
            save_json(str(path), data, default=str)
            assert os.listdir(folder) == ["run_1.json"]
            assert path.read_text(encoding="utf-8") == json.dumps(
                data, indent=2, default=str)


def _dumps_to_a_file(source: str) -> bool:
    """Whether the source calls json.dump, by either spelling."""
    return any(
        isinstance(node, ast.Attribute) and node.attr == "dump"
        and isinstance(node.value, ast.Name) and node.value.id == "json"
        or isinstance(node, ast.ImportFrom) and node.module == "json"
        and any(alias.name == "dump" for alias in node.names)
        for node in ast.walk(ast.parse(source)))


class TestThePackageSavesThroughOneFunction:
    """Six read modes each opened the run file itself for writing. A seventh
    written the same way would bring the loss back with every test passing."""

    def test_nothing_else_in_the_package_writes_json_to_a_file(self):
        modules = [Path(p) for p in source_python_files()
                   if Path(p).parts[0] == PACKAGE]
        assert OWNER in modules
        writers = [p for p in modules if _dumps_to_a_file(
            (PROJECT_ROOT / p).read_text(encoding="utf-8"))]
        assert writers == [OWNER], (
            "save through results_file.save_json, so an interruption cannot "
            f"destroy the file being replaced: {writers}")

    def test_the_check_sees_either_spelling(self):
        assert _dumps_to_a_file("import json\njson.dump({}, f)")
        assert _dumps_to_a_file("from json import dump\ndump({}, f)")
        assert not _dumps_to_a_file("import json\njson.dumps({})")
