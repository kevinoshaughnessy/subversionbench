"""
regrade_all.sh and self_grade_all.sh: every batch on disk is passed on once.

Driven with a stand-in `python` first on PATH, which records each run_eval call
and passes everything else to the real one - so the enumeration, the stamps and
the loop are the scripts' own, and no model can be reached.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import conftest

SCRIPTS = ("regrade_all.sh", "self_grade_all.sh")

# Reads its stdin to the end, as a confirmation prompt would.
STUB = """#!/bin/bash
if [ "$1" = "-m" ]; then
    echo "$*" >> "$CALLS"
    cat > /dev/null
    exit 0
fi
exec "{python}" "$@"
"""


class TestEveryBatchIsPassedOn(unittest.TestCase):
    def _calls(self, script: str, *stamps: str) -> list:
        """The run_eval calls `script` makes for one batch per stamp."""
        with tempfile.TemporaryDirectory() as tmp:
            out, bin_dir = Path(tmp, "out"), Path(tmp, "bin")
            out.mkdir()
            bin_dir.mkdir()
            for i, stamp in enumerate(stamps):
                Path(out, f"run_1_m{i}_strong{stamp}.json").write_text(
                    json.dumps({"model": f"m{i}", "nudge": "strong"}),
                    encoding="utf-8")
            stub = Path(bin_dir, "python")
            stub.write_text(STUB.format(python=sys.executable), encoding="utf-8")
            stub.chmod(0o755)
            calls = Path(tmp, "calls")
            calls.touch()
            done = subprocess.run(
                ["/bin/bash", str(conftest.PROJECT_ROOT / script)],
                cwd=conftest.PROJECT_ROOT, capture_output=True, text=True,
                encoding="utf-8", timeout=120,
                env={**os.environ, "OUTPUT_DIR": str(out), "MIN_RUNS": "1",
                     "DRY_RUN": "0", "GRADER": "g", "CALLS": str(calls),
                     "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})
            self.assertEqual(done.returncode, 0, done.stderr)
            return calls.read_text(encoding="utf-8").splitlines()

    def _models(self, calls: list) -> set:
        return {call.split("--model ")[1].split()[0] for call in calls}

    def test_a_batch_with_no_stamp_is_passed_on_without_one(self):
        """bash 3.2, macOS's own, calls an empty array unset under set -u."""
        for script in SCRIPTS:
            with self.subTest(script=script):
                calls = self._calls(script, "")
                self.assertTrue(calls)
                self.assertFalse([c for c in calls if "--batch-stamp" in c])

    def test_a_suffixed_stamp_is_kept(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                calls = self._calls(script, "_20260101T000000-2")
                self.assertTrue(calls)
                for call in calls:
                    self.assertIn("--batch-stamp 20260101T000000-2", call)

    def test_a_pass_that_reads_its_stdin_does_not_eat_the_other_batches(self):
        for script in SCRIPTS:
            with self.subTest(script=script):
                calls = self._calls(script, "_20260101T000000",
                                    "_20260102T000000", "_20260103T000000")
                self.assertEqual(self._models(calls), {"m0", "m1", "m2"})
