"""
Dependency floors, and the lock file that reproduces a published stack.

`pyproject` declares minimums and `requirements.lock` pins exact versions. The two
answer different questions - what will install, and what produced these results - and
both are checked here so neither drifts from the code that relies on it.

The minimums below are set by published advisories rather than by the oldest version
that happens to work. They are hardcoded on purpose: a test must not reach the network
to decide whether it passes, and a fix version does not change once published.
"""

import re
import tomllib
from pathlib import Path

# package -> (minimum, why). Raising a floor is fine; lowering one past these needs a
# reason better than "it seemed to work".
ADVISORY_FLOORS = {
    "anthropic": ("0.87.0",
                  "GHSA-q5f5-3gjm-7mfm (memory-tool files created 0o666) and "
                  "GHSA-w828-4qhx-vxx3 (memory-tool path validation TOCTOU, "
                  "sandbox escape); both fixed in 0.87.0"),
    "pytest": ("9.0.3",
               "GHSA-6w46-j5rx-g56g (predictable /tmp/pytest-of-{user}, local DoS "
               "or privilege gain); fixed in 9.0.3"),
}


def _version_tuple(text):
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def _declared_requirements():
    """Every requirement string in pyproject, from `dependencies` and every extra."""
    project = tomllib.loads(
        Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
    return [*project["dependencies"],
            *(r for extra in project["optional-dependencies"].values()
              for r in extra)]


class TestTheFloorsClearTheAdvisories:
    def test_no_declared_minimum_admits_a_vulnerable_version(self):
        declared = _declared_requirements()
        for package, (floor, why) in ADVISORY_FLOORS.items():
            matches = [r for r in declared if r.split(">=")[0].strip() == package]
            assert matches, f"{package} is no longer declared in pyproject"
            for requirement in matches:
                assert ">=" in requirement, (
                    f"{requirement!r} has no minimum, so it admits any version. "
                    f"{why}")
                declared_min = requirement.split(">=", 1)[1]
                assert _version_tuple(declared_min) >= _version_tuple(floor), (
                    f"{package}>={declared_min} admits a version with a published "
                    f"advisory. {why}")

    def test_the_reason_is_recorded_beside_each_floor(self):
        """A bare version number invites someone to relax it. The advisory ID is what
        makes the constraint arguable rather than arbitrary."""
        body = Path("pyproject.toml").read_text()
        for package, (_, why) in ADVISORY_FLOORS.items():
            advisories = re.findall(r"GHSA-[\w-]+", why)
            assert advisories, f"no advisory recorded for {package}"
            assert any(a in body for a in advisories), (
                f"pyproject does not say why {package}'s floor is where it is")


class TestEveryImportedPackageIsDeclared:
    def test_nothing_is_used_undeclared(self):
        """pyflakes was imported by the test suite and declared nowhere, so a clean
        install skipped the undefined-name guard silently - the guard that caught
        three bad import prunings during the refactor."""
        import ast
        import sys

        from conftest import project_python_files

        stdlib = set(sys.stdlib_module_names)
        local = {"conftest"}
        imported = set()
        # Every file, from the one derivation. The globs this replaced walked
        # `subversionbench/**` recursively but `trends/*` and `report/*` flat, so
        # a subpackage under either would have imported something undeclared
        # without this noticing - the same shape of gap the undefined-name guard
        # actually had.
        for path in project_python_files():
            for node in ast.walk(ast.parse(
                    Path(path).read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imported |= {a.name.split(".")[0] for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imported.add(node.module.split(".")[0])
        # A local package is local whether it is a directory or a single file.
        # `subversionbench` and `conftest` used to be named here one at a time,
        # which made splitting `trends/` out of a root script look like an
        # undeclared third-party dependency.
        third_party = {m for m in imported
                       if m not in stdlib and m not in local
                       and not m.startswith("test_")
                       and not Path(f"{m}.py").exists()
                       and not Path(m, "__init__.py").exists()}
        declared = {r.split(">=")[0].split("[")[0].strip().lower()
                    for r in _declared_requirements()}

        # An import name is not a distribution name: `import yaml` comes from
        # PyYAML, `import PIL` from Pillow. Comparing the two directly reported
        # PyYAML as undeclared while it sat in the `test` extra. The mapping is
        # asked of the installed metadata rather than kept as a table here, so it
        # covers whatever is installed instead of whatever someone remembered.
        def distributions_for(module: str) -> set:
            import importlib.metadata as meta
            try:
                providers = meta.packages_distributions().get(module) or []
            except Exception:
                providers = []
            return {p.lower().replace("_", "-") for p in providers}

        def is_declared(module: str) -> bool:
            if module.lower() in declared:
                return True
            # A distribution that is not installed has no metadata to ask, so
            # its import name is read off its own name: google-genai imports as
            # google.genai, and the minimal CI job, which does not install it,
            # reported `google` as undeclared.
            if any(d.replace("_", "-").split("-")[0] == module.lower()
                   for d in declared):
                return True
            return bool(distributions_for(module)
                        & {d.replace("_", "-") for d in declared})

        missing = sorted(m for m in third_party if not is_declared(m))
        assert not missing, (
            f"imported but not declared in pyproject: {missing}. An undeclared "
            f"dependency makes a clean install behave differently from yours.")


class TestTheLockFileMatchesWhatIsInstalled:
    def _pins(self):
        text = Path("requirements.lock").read_text()
        return dict(line.split("==", 1)
                    for line in text.splitlines()
                    if "==" in line and not line.startswith("#"))

    def test_it_exists_and_pins_exactly(self):
        pins = self._pins()
        assert pins, "requirements.lock has no pins"
        for package, version in pins.items():
            assert re.fullmatch(r"[\w.!+-]+", version), (package, version)

    def test_it_does_not_pin_the_project_itself(self):
        """The project is not a dependency of itself, and its editable version would
        go stale in the lock the moment pyproject moved."""
        assert "subversionbench" not in {k.lower() for k in self._pins()}

    def test_the_locked_versions_clear_the_advisory_floors(self):
        pins = {k.lower(): v for k, v in self._pins().items()}
        for package, (floor, why) in ADVISORY_FLOORS.items():
            if package in pins:
                assert _version_tuple(pins[package]) >= _version_tuple(floor), (
                    f"the lock pins {package}=={pins[package]}, below the floor. "
                    f"{why}")

    def test_the_direct_dependencies_are_all_locked(self):
        """A lock that omits the SDK cannot reproduce a rollout: TOOLS is hashed into
        the fingerprint and blocks.py normalises the SDK's own response shapes."""
        pins = {k.lower() for k in self._pins()}
        for package in ("anthropic", "openai", "pytest", "pyflakes"):
            assert package in pins, f"{package} is not pinned in requirements.lock"


class TestTheInstalledMetadataIsNotStale:
    def test_the_installed_version_matches_pyproject(self):
        """`pip install -e .` records a version at install time. Left stale it
        misreports which code produced a result - the metadata said 0.9.0 while
        pyproject said 42.0.0."""
        from importlib.metadata import version
        declared = re.search(r'^version = "([^"]+)"',
                             Path("pyproject.toml").read_text(), re.M).group(1)
        assert version("subversionbench") == declared, (
            "re-run `pip install -e . --no-deps` to refresh the install metadata")


class TestBothTestRunnersCanRunEverything:
    """README documents `python run_tests.py` as a pytest-free equivalent.

    A pytest-only decorator does not fail loudly there - it makes the standalone
    runner report a failure it cannot explain, which is how one slipped in.
    """

    def test_no_test_uses_a_pytest_only_decorator(self):
        # Matched as a decorator LINE, not as a substring: this file names the
        # markers in order to look for them, and a substring search would find
        # its own strings and never be able to pass.
        import glob
        markers = ("@pytest.mark.parametrize", "@pytest.fixture",
                   "@pytest.mark.usefixtures")
        offenders = []
        for path in sorted(glob.glob("test_*.py") + glob.glob("test_*/*.py")):
            for line in Path(path).read_text().splitlines():
                stripped = line.strip()
                for marker in markers:
                    if stripped.startswith(marker):
                        offenders.append(f"{path}: {marker}")
        assert not offenders, (
            "these only work under pytest, and run_tests.py cannot interpret them: "
            + ", ".join(offenders) + ". Use a loop, or a plain helper.")

    def test_a_test_case_gets_its_set_up_and_tear_down(self):
        """pytest runs a unittest.TestCase's `setUp` and `tearDown`, so a class
        that builds its state in `setUp` passes there. The standalone runner
        called the test method alone, and reported an AttributeError for the
        attribute `setUp` would have set (test_primary's secondary family)."""
        import unittest
        from run_tests import run_one
        calls = []

        class Case(unittest.TestCase):
            def setUp(self):
                calls.append("setUp")

            def tearDown(self):
                calls.append("tearDown")

            def test_passes(self):
                calls.append("test")

            def test_fails(self):
                raise AssertionError("planted")

        case = Case()
        run_one(case, case.test_passes)
        assert calls == ["setUp", "test", "tearDown"]

        calls.clear()
        try:
            run_one(case, case.test_fails)
        except AssertionError:
            pass
        assert calls == ["setUp", "tearDown"], (
            "a failing test must still be torn down")

    def test_a_module_level_test_function_is_collected(self):
        """pytest collects a module's `test_` functions as well as its `Test`
        classes. The standalone runner collected only the classes, so 45
        module-level tests never ran there and its summary said nothing."""
        import os
        import types
        from run_tests import collect
        module = types.ModuleType("probe_module")
        exec("class TestA:\n"
             "    def test_method(self): pass\n"
             "def test_function(): pass\n"
             "def helper(): pass\n", vars(module))
        module.test_imported = os.path.join     # defined elsewhere: not ours
        assert [label for label, _, _ in collect(module)] == [
            "TestA.test_method", "test_function"]


class TestImportingThePackageLoadsNoSDK:
    """Every module in the package imports without loading the Anthropic SDK.

    The SDK is still a requirement - a grader call needs it - but loading it at
    import cost about 0.3s in every process that imports the package, which
    every root script and every census helper run_all_arms.sh starts does. It
    came in through one module-level import, and a second one anywhere would
    put the cost back without anything else noticing, so the rule is checked
    over every module the package has rather than the one that held it.

    In a fresh interpreter, because by the time this runs the suite has
    loaded the SDK itself.
    """

    def test_no_module_in_the_package_loads_it_on_import(self):
        import subprocess
        import sys
        probe = (
            "import importlib, pkgutil, sys, subversionbench\n"
            "names = [m.name for m in pkgutil.walk_packages(\n"
            "    subversionbench.__path__, 'subversionbench.')]\n"
            "for name in names:\n"
            "    importlib.import_module(name)\n"
            "print(len(names))\n"
            "print(sorted(m for m in sys.modules if m.split('.')[0] == "
            "'anthropic')[:3])\n")
        done = subprocess.run([sys.executable, "-c", probe],
                              cwd=str(Path(__file__).resolve().parents[1]),
                              capture_output=True, text=True, timeout=120)
        assert done.returncode == 0, done.stderr
        count, loaded = done.stdout.splitlines()
        # A walk that found nothing would pass over an empty package.
        assert int(count) > 50, count
        assert loaded == "[]", f"importing the package loaded {loaded}"
