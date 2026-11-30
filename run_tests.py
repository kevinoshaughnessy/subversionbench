"""
Standalone test runner for SubversionBench — works without pytest.

Prefer `pytest` when it's available; this exists so the suite is still
runnable in a bare environment. Test modules, classes and functions are
discovered rather than listed, so a new test file, class or function is picked
up automatically.

Run: python run_tests.py [test_sandbox.py ...]
"""

import sys
import inspect
import pathlib
import importlib
import importlib.util
import traceback
import unittest

from conftest import FIXTURE_FACTORIES

HERE = pathlib.Path(__file__).parent


def _skip_types() -> tuple:
    """Every exception that means "skipped", whichever mechanism raised it.

    `pytest.skip` raises `Skipped`, which derives from BaseException and NOT
    from Exception - so the `except Exception` below never saw it. An absent
    optional extra did not fail a test here, it terminated the whole run with a
    traceback: every test after the first skip silently never ran, and no result
    summary was printed at all. That is the failure this runner exists to avoid.

    `pytest.skip.Exception` rather than `_pytest.outcomes.Skipped`: the same
    class by a public name. Reaching into `_pytest` made the declared-dependency
    guard flag `_pytest` as an undeclared third-party import, which is correct -
    a private module is not part of the interface pytest promises.
    """
    types = [unittest.SkipTest]
    try:
        import pytest
        types.append(pytest.skip.Exception)
    except ImportError:
        pass                    # no pytest here, which is the point of this file
    return tuple(types)


SKIPPED = _skip_types()


def _load(path: pathlib.Path):
    """Import one test file by location, wherever it sits."""
    name = ".".join(path.relative_to(HERE).with_suffix("").parts)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def discover_modules(argv):
    """
    Test modules to run: those named on the command line, else all of them.

    Recursive, and loaded by path rather than by importable name. The test tree
    mirrors the package tree - test_grading/, test_readmodes/ and
    test_reporting/facts/ beside the packages of those names - and a top-level
    glob silently ran 363 of 495 tests while reporting success, which is worse
    than failing.
    """
    if argv:
        paths = [pathlib.Path(a) for a in argv]
    else:
        paths = sorted(HERE.rglob("test_*.py"))
        paths = [p for p in paths
                 if not any(part.startswith(".") or part == "eval_results"
                            for part in p.parts)]
    return [_load(p if p.is_absolute() else HERE / p) for p in paths]


def collect(module) -> list:
    """Every test one module defines, as (label, instance, method) triples.

    Module-level `test_` functions as well as `Test` classes, because pytest
    collects both. Only the classes were collected, so 45 module-level tests in
    nine files never ran here, and the summary counted only what did run.
    A function's instance is None, which `run_one` treats as having no set-up.
    """
    tests = []
    for name, obj in vars(module).items():
        if getattr(obj, "__module__", None) != module.__name__:
            continue
        if inspect.isclass(obj) and name.startswith("Test"):
            instance = obj()
            for method_name in sorted(
                    m for m in dir(instance) if m.startswith("test_")):
                tests.append((f"{name}.{method_name}", instance,
                              getattr(instance, method_name)))
        elif inspect.isfunction(obj) and name.startswith("test_"):
            tests.append((name, None, obj))
    return tests


def run_one(instance, method):
    """Run one test method with the set-up and fixtures pytest would give it.

    `setUp` and `tearDown` are honoured for a unittest.TestCase because pytest
    runs them: a class that builds its state in `setUp` passed there and failed
    here with an AttributeError on the attribute `setUp` would have set.
    """
    # Honoured because pytest honours it, and a class that guards
    # an optional dependency there would otherwise be skipped by
    # one runner and exploded by the other.
    if hasattr(instance, "setup_method"):
        instance.setup_method(method)
    is_case = isinstance(instance, unittest.TestCase)
    if is_case:
        instance.setUp()
    try:
        # Build whichever fixtures this test's signature asks for.
        kwargs = {
            name: factory()
            for name, factory in FIXTURE_FACTORIES.items()
            if name in inspect.signature(method).parameters
        }
        method(**kwargs)
    finally:
        if is_case:
            instance.tearDown()


def run():
    modules = discover_modules(sys.argv[1:])
    if not modules:
        print("No test modules found.")
        return 1

    passed = failed = skipped = 0
    errors = []

    for module in modules:
        tests = collect(module)
        print(f"\n{module.__name__} ({len(tests)} test(s))")

        for label, instance, method in tests:
            try:
                run_one(instance, method)
                passed += 1
                print(f"  PASS  {label}")
            except SKIPPED as e:
                # A skip is not a failure, and `pytest.skip` is not an
                # Exception - see _skip_types(). Both mechanisms land here.
                skipped += 1
                print(f"  SKIP  {label}: {e}")
            except Exception as e:
                failed += 1
                errors.append((label, e))
                print(f"  FAIL  {label}: {e}")

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed, {skipped} skipped, "
          f"{passed + failed + skipped} total")
    print(f"{'='*60}")

    if errors:
        print("\nFailures:")
        for label, err in errors:
            print(f"\n  {label}:")
            traceback.print_exception(type(err), err, err.__traceback__)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
