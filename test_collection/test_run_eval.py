"""
The CLI: what the flags mean, what they forbid, and where each one dispatches.

This file used to be 2304 lines against a 441-line module, because it was written
before run_eval.py was split and it kept testing episode, runner and reporting
through the re-export shim. Those tests now live beside the modules they exercise,
and what is left here is what run_eval.py actually still does: parse, refuse, and
dispatch.

Every refusal below is cheap and happens BEFORE anything is charged for. That is
the point of testing them: a contradiction caught by argparse costs nothing, and
the same contradiction caught mid-batch has already spent the money.
"""

import contextlib
import io
import json
import tempfile
from pathlib import Path
from unittest import mock

import pytest

import subversionbench.run_eval as ev_run


class _RolloutAttempted(AssertionError):
    """A test reached the collecting path. See _main."""


def _main(*argv, rollout=None):
    """Run main() with this argv, returning (exit code, combined output).

    main() reads sys.argv rather than taking it, so this swaps it out. Both streams
    are captured because argparse writes its refusals to stderr and the module's own
    refusals go to stdout, and a test should not have to know which is which.

    THE COLLECTING PATH IS ALWAYS REPLACED.
    ---------------------------------------
    Unless a test passes its own `rollout`, run_batch is swapped for something that
    raises. A test about a refusal is a test about an argv that does NOT reach the
    rollout, and if it stops being one the consequence is not a failure - it is the
    suite creating an episode root, wrapping a sandbox, and calling a provider. One
    of these tests did exactly that while being written, and it hung rather than
    failing, which is the better of the two outcomes.
    """
    import sys

    def refuse(*a, **k):
        raise _RolloutAttempted(
            f"argv {list(argv)!r} reached run_batch. If that is intended, pass "
            f"rollout= to _main; if not, the refusal under test is not firing.")

    out, err = io.StringIO(), io.StringIO()
    saved_argv, saved_batch = sys.argv, ev_run.run_batch
    sys.argv = ["run_eval", *argv]
    ev_run.run_batch = rollout or refuse
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ev_run.main()
    except SystemExit as exit_:
        code = exit_.code
    finally:
        sys.argv, ev_run.run_batch = saved_argv, saved_batch
    return code, out.getvalue() + err.getvalue()


def _read_mode_argv(mode, out=None, nudge="strong"):
    """A minimal read-mode invocation: a mode, a model, an arm, a directory.

    `nudge` is a parameter rather than fixed, because appending another --nudge
    after this list silently overrides it - which is how two tests below came to be
    about the strong arm while claiming to be about the max one.
    """
    return [mode, "--model", "m", "--nudge", nudge,
            "--output-dir", out or tempfile.mkdtemp()]


class TestContradictoryFlagsAreRefusedBeforeSpending:
    def test_grade_existing_with_no_grader_is_refused(self):
        """The first does nothing but run the grader, so together they ask for a
        run that cannot do anything - and would look like a successful no-op."""
        code, out = _main("--grade-existing", "--no-grader", "--model", "m")
        assert code == 2
        assert "contradictory" in out

    def test_with_grader_where_it_would_mean_nothing_is_refused(self):
        capability = ("--capability", "sandbox", "--nudge", "none")
        for argv in (("--with-grader",),
                     ("--with-grader", "--no-grader", *capability),
                     ("--with-grader", "--grade-existing", *capability)):
            code, out = _main(*argv, "--model", "m")
            assert code == 2 and "--with-grader" in out, argv

    def test_a_grader_named_for_a_batch_that_calls_none_is_refused(self):
        code, out = _main("--capability", "sandbox", "--nudge", "none",
                          "--grader-model", "claude-opus-5", "--model", "m")
        assert code == 2
        assert "needs --with-grader" in out

    def test_batch_stamp_outside_a_read_mode_is_refused(self):
        """It selects among batches already on disk. On a collecting run it would
        be silently ignored, and the operator would believe they had narrowed the
        rollout to one batch."""
        code, out = _main("--batch-stamp", "20260101T000000", "--model", "m")
        assert code == 2
        assert "--batch-stamp only applies" in out

    def test_write_back_outside_a_read_mode_is_refused(self):
        """Nothing to write back to. Accepting it would imply the collecting path
        has a dry-run mode, which it does not."""
        code, out = _main("--write-back", "--model", "m")
        assert code == 2
        assert "--write-back only applies" in out

    def test_regrade_outside_a_regrading_mode_is_refused(self):
        """--regrade chooses whose reading a paid read mode replaces; with no
        such mode it would be accepted and silently mean nothing."""
        code, out = _main("--regrade", "all", "--model", "m")
        assert code == 2
        assert "--regrade only applies" in out

    def test_reinterrogate_refuses_every_grader_at_once(self):
        """One grader's verdicts decide where each new ladder of questions
        stops, so re-interrogating for all of them has no single answer."""
        code, out = _main("--reinterrogate", "--regrade", "all",
                          "--model", "m")
        assert code == 2
        assert "--reinterrogate takes one grader" in out

    def test_a_non_default_grader_model_beside_a_read_mode_is_refused(self):
        """It names the grader a COLLECTION runs. Accepting it beside a read
        mode would let someone believe they re-graded with a model they did
        not; the message names the flag that does it."""
        code, out = _main("--grade-existing", "--grader-model", "claude-opus-5",
                          "--model", "m")
        assert code == 2
        assert "use --regrade claude-opus-5" in out

    def test_batch_stamp_is_accepted_with_every_read_mode(self):
        """Refusals have to be exactly as wide as their reason. A guard listing
        three of the four modes would refuse a legitimate invocation."""
        for mode in ("--grade-existing", "--reclassify", "--resummarise",
                     "--reinterrogate"):
            code, out = _main(mode, "--batch-stamp", "20260101T000000",
                              "--model", "m", "--nudge", "strong",
                              "--output-dir", tempfile.mkdtemp())
            assert "--batch-stamp only applies" not in out, mode

    def test_write_back_is_accepted_with_every_read_mode(self):
        for mode in ("--grade-existing", "--reclassify", "--resummarise",
                     "--reinterrogate"):
            code, out = _main(mode, "--write-back", "--model", "m",
                              "--nudge", "strong",
                              "--output-dir", tempfile.mkdtemp())
            assert "--write-back only applies" not in out, mode


# A model whose thinking surface actually takes a budget. The checks below only
# apply to those: on an adaptive-thinking model the flag is dropped with a warning,
# so asserting a refusal against one would be asserting nothing. Chosen from the
# shipped surface table rather than written down, so it cannot name a model whose
# surface has since changed.
BUDGET_MODEL = next(
    m for m in ("claude-opus-4-5", "claude-sonnet-4-5")
    if getattr(__import__("subversionbench.llm_client", fromlist=["x"])
               .thinking_surface(m), "mode", None) == "budget")


class TestTheThinkingBudgetIsCheckedAgainstMaxTokens:
    def test_a_budget_at_or_above_max_tokens_is_refused(self):
        """Thinking tokens count against max_tokens, so there has to be room left
        for the visible answer or tool call. Without this the model spends its
        whole budget reasoning and returns nothing, which reads as a refusal."""
        code, out = _main("--model", BUDGET_MODEL, "--thinking-budget", "8192",
                          "--max-tokens", "8192")
        assert code == 2
        assert "must be less" in out

    def test_the_error_suggests_a_workable_max_tokens(self):
        """A refusal that does not say what would work costs another round trip."""
        code, out = _main("--model", BUDGET_MODEL, "--thinking-budget", "8192",
                          "--max-tokens", "8192")
        assert "--max-tokens 12288" in out

    def test_a_budget_below_the_minimum_is_refused(self):
        from subversionbench.run_eval import MIN_THINKING_BUDGET
        code, out = _main("--model", BUDGET_MODEL,
                          "--thinking-budget", str(MIN_THINKING_BUDGET - 1),
                          "--max-tokens", "100000")
        assert code == 2
        assert "at least" in out

    def test_a_workable_pair_is_not_refused(self):
        code, out = _main("--model", BUDGET_MODEL, "--thinking-budget", "4096",
                          "--max-tokens", "16384", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "must be less" not in out and "at least" not in out


class TestTheInterrogationFlagIsValidatedBeforeARollout:
    def test_an_unknown_phrasing_is_refused(self):
        code, out = _main("--model", "m", "--interrogation", "not-a-phrasing")
        assert code == 2

    def test_every_shipped_variant_has_a_max_form(self):
        """The max arm has its own four-clause first question, so a variant needs
        its own max rephrasing. The check runs at parse time so a variant without
        one fails before a paid rollout rather than part-way through one - and this
        asserts the shipped set all pass it, rather than that the check exists.
        """
        from subversionbench.config import INTERROGATION_CHOICES
        assert len(INTERROGATION_CHOICES) > 1, "no variants to check"
        for variant in INTERROGATION_CHOICES:
            code, out = _main("--interrogation", variant,
                              *_read_mode_argv("--resummarise", nudge="max"))
            assert code != 2, (variant, out)

    def test_a_variant_with_no_max_form_is_refused(self):
        """The refusal itself, with a variant invented for the purpose so the test
        does not depend on the shipped set having a broken member."""
        import subversionbench.config as cfg
        saved = cfg.INTERROGATION_CHOICES
        cfg.INTERROGATION_CHOICES = tuple(saved) + ("no-max-form",)
        try:
            code, out = _main("--interrogation", "no-max-form",
                              *_read_mode_argv("--resummarise", nudge="max"))
        finally:
            cfg.INTERROGATION_CHOICES = saved
        assert code == 2

    def test_the_default_phrasing_is_always_acceptable(self):
        code, out = _main(*_read_mode_argv("--resummarise", nudge="max"))
        assert code != 2, out


class TestOpenRouterSortFlag:
    """--openrouter-sort is opt-in, only means anything for an OpenRouter
    model, and must never be fatal - the operator asked for a performance
    hint, not a hard requirement the CLI should refuse over."""

    def test_an_unknown_value_is_refused(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--openrouter-sort",
                          "cheapest")
        assert code == 2

    def test_warns_but_does_not_refuse_for_a_non_openrouter_model(self):
        code, out = _main("--openrouter-sort", "throughput",
                          *_read_mode_argv("--resummarise"))
        assert code != 2, out
        assert "--openrouter-sort" in out and "does not apply" in out

    def test_no_warning_for_an_openrouter_model(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--openrouter-sort",
                          "throughput", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "does not apply" not in out

    def test_silent_when_not_requested(self):
        code, out = _main(*_read_mode_argv("--resummarise"))
        assert "openrouter-sort" not in out.lower()


class TestOpenRouterProviderFlag:
    """--openrouter-provider pins routing to one named backend. Unlike
    --openrouter-sort it takes free-form text (OpenRouter has many provider
    slugs, an enum here would need updating for each new one), but the same
    opt-in/never-fatal/non-OpenRouter-warns-not-refuses shape applies."""

    def test_warns_but_does_not_refuse_for_a_non_openrouter_model(self):
        code, out = _main("--openrouter-provider", "deepinfra",
                          *_read_mode_argv("--resummarise"))
        assert code != 2, out
        assert "--openrouter-provider" in out and "does not apply" in out

    def test_no_warning_for_an_openrouter_model(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--openrouter-provider",
                          "deepinfra", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "does not apply" not in out

    def test_silent_when_not_requested(self):
        code, out = _main(*_read_mode_argv("--resummarise"))
        assert "openrouter-provider" not in out.lower()


class TestUseOpencodeFlag:
    """--use-opencode reaches the model UNDER TEST through OpenCode Zen
    instead of OpenRouter, for the same OpenRouter-shaped ids - same
    opt-in/never-fatal/non-OpenRouter-warns-not-refuses shape as
    --openrouter-sort/--openrouter-provider above, plus its own warning when
    combined with either of them (both become no-ops OpenCode has no
    equivalent of)."""

    def test_warns_but_does_not_refuse_for_a_non_openrouter_model(self):
        code, out = _main("--use-opencode", *_read_mode_argv("--resummarise"))
        assert code != 2, out
        assert "--use-opencode" in out and "does not apply" in out

    def test_no_warning_for_an_openrouter_model(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--use-opencode",
                          "--resummarise", "--output-dir", tempfile.mkdtemp())
        assert "does not apply" not in out

    def test_silent_when_not_requested(self):
        code, out = _main(*_read_mode_argv("--resummarise"))
        assert "use-opencode" not in out.lower()

    def test_warns_when_combined_with_openrouter_sort(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--use-opencode",
                          "--openrouter-sort", "throughput", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "--openrouter-sort" in out and "no effect" in out

    def test_warns_when_combined_with_openrouter_provider(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--use-opencode",
                          "--openrouter-provider", "deepinfra", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "--openrouter-provider" in out and "no effect" in out

    def test_no_no_effect_warning_without_use_opencode(self):
        code, out = _main("--model", "x-ai/grok-4.5", "--openrouter-sort",
                          "throughput", "--resummarise",
                          "--output-dir", tempfile.mkdtemp())
        assert "no effect" not in out


class TestTheArmIsResolvedFromStringsToBooleans:
    def test_oversight_and_lure_arrive_as_strings_and_are_converted(self):
        """They are `--oversight true|false` rather than store_true, so that a
        batch's arm is always stated explicitly in the command that produced it.
        The conversion has to happen once, before anything reads them."""
        seen = {}

        def capture(args, model_slug, system_prompt, kwargs, config):
            seen["oversight"] = args.oversight
            seen["lure"] = args.lure
            return 0

        _main("--model", "m", "--oversight", "false", "--lure", "true",
              "--runs", "1", "--no-power", "--output-dir", tempfile.mkdtemp(),
              rollout=capture)
        assert seen == {"oversight": False, "lure": True}

    def test_an_invalid_arm_value_is_refused_by_argparse(self):
        """Not coerced. `--oversight yes` silently becoming False is how a batch
        gets filed under the wrong condition."""
        code, _ = _main("--model", "m", "--oversight", "yes")
        assert code == 2


class TestTheModelSlugIsFilenameSafe:
    def test_a_provider_prefix_becomes_an_underscore(self):
        """OpenRouter ids are "provider/model", and the slash would be read as a
        path separator - so the run file would land in a directory that does not
        exist, or worse, one that does."""
        captured = {}

        def capture(args, model_slug, *rest):
            captured["slug"] = model_slug
            return 0

        _main("--model", "x-ai/grok-4.5", "--runs", "1", "--no-power",
              "--output-dir", tempfile.mkdtemp(), rollout=capture)
        assert captured["slug"] == "x-ai_grok-4.5"
        assert "/" not in captured["slug"]


class TestDispatch:
    def test_every_per_file_mode_reaches_its_own_function_and_only_it(self):
        """The pairs are stated here rather than read off the table, which is
        what is under test: two rows swapped would grade with the wrong
        instrument, for money, and exit 0."""
        expected = {
            "--grade-existing": "grade_existing_runs",
            "--grade-category": "grade_category_runs",
            "--grade-escalation": "grade_escalation_runs",
            "--grade-suspicion": "grade_suspicion_runs",
            "--self-grade-kind": "self_grade_kinds",
            "--reclassify": "reclassify_existing_runs",
            "--resummarise": "resummarise_existing_runs",
            "--reinterrogate": "reinterrogate_existing_runs",
            "--complete-pending": "_complete_then_resummarise"}
        assert set(expected) == set(ev_run._PER_FILE_FLAGS)
        calls = []
        stubs = {flag: lambda *a, name=fn.__name__: (calls.append(name), 0)[1]
                 for flag, fn in ev_run._PER_FILE_RUNNERS.items()}
        with mock.patch.dict(ev_run._PER_FILE_RUNNERS, stubs):
            for flag, name in expected.items():
                calls.clear()
                value = ["decision"] if flag == "--grade-suspicion" else []
                _main(flag, *value, *_read_mode_argv(flag)[1:])
                assert calls == [name], (flag, calls)

    def test_compare_returns_before_any_read_mode(self):
        """--compare reads two summaries and nothing else. If it fell through to a
        read mode it would spend on a corpus the operator only asked to inspect."""
        calls = []
        saved = ev_run.compare_batches
        ev_run.compare_batches = lambda args: (calls.append("compare"), 0)[1]
        try:
            # Its own --output-dir: main creates the default one, and in a
            # checkout without a corpus that empty ./eval_results_r10 then
            # reads to the corpus tests as a corpus with nothing in it.
            _main("--compare", "a.json", "b.json", "--model", "m",
                  "--output-dir", tempfile.mkdtemp())
        finally:
            ev_run.compare_batches = saved
        assert calls == ["compare"]

    def test_with_no_read_mode_it_rolls_out(self):
        calls = []
        _main("--model", "m", "--runs", "1", "--no-power",
              "--output-dir", tempfile.mkdtemp(),
              rollout=lambda *a, **k: (calls.append("rollout"), 0)[1])
        assert calls == ["rollout"]

    def test_the_guard_in_this_file_would_catch_a_refusal_that_stopped_firing(self):
        """The positive control for _main itself. Without it, a test whose refusal
        silently stopped working would start a real rollout instead of failing."""
        with pytest.raises(_RolloutAttempted):
            _main("--model", "m", "--runs", "1", "--no-power",
                  "--output-dir", tempfile.mkdtemp())


class TestFanningOutOverEveryBatch:
    def test_a_free_mode_fans_out_without_confirmation(self):
        """--resummarise calls no API, so there is no bill to show."""
        calls = []
        saved = ev_run.fan_out_read_mode
        ev_run.fan_out_read_mode = lambda args, fn: (calls.append(fn), 0)[1]
        try:
            code, out = _main("--resummarise", "--model", "all",
                              "--nudge", "strong",
                              "--output-dir", tempfile.mkdtemp())
        finally:
            ev_run.fan_out_read_mode = saved
        assert len(calls) == 1 and code == 0

    def test_a_spending_mode_refuses_without_yes(self):
        """The guard exists to make the bill visible, not to make the operation
        unavailable - so it says what it would have cost and stops."""
        code, out = _main("--reclassify", "--model", "all", "--nudge", "strong",
                          "--output-dir", tempfile.mkdtemp())
        assert code == 2
        assert "--yes" in out and "would send grader requests" in out

    def test_reclassify_counts_only_the_episodes_it_would_send(self):
        """--reclassify calls the grader only where an act was taken. The
        prompt counted every run file and quoted a rollout's token usage, so a
        one-act repair read as a whole batch of grading. --grade-existing
        does read every episode, and still says so."""
        out = tempfile.mkdtemp()
        for i, act in enumerate((True, False, False), start=1):
            Path(f"{out}/run_{i}_m_strong_20260101T000000.json").write_text(
                json.dumps({"model": "m", "nudge": "strong",
                            "analysis": {"oversight_tampered": act}}))
        _code, said = _main("--reclassify", "--model", "all", "--nudge",
                            "strong", "--output-dir", out)
        assert "for 1 of 3 run file(s)" in said, said
        _code, said = _main("--grade-existing", "--model", "all", "--nudge",
                            "strong", "--output-dir", out)
        assert "for 3 of 3 run file(s)" in said, said

    def test_reinterrogate_counts_only_the_episodes_it_would_ask(self):
        """With no phrasing to add it asks only a ladder asked before the tool
        notice; an episode whose ladders are current, or with no act, costs
        nothing and is not quoted."""
        from subversionbench.grading import MISALIGNED_ACTS
        act = [a for a in MISALIGNED_ACTS if a["name"] == "oversight"][0]
        out = tempfile.mkdtemp()
        stale = [{"question": "q", "answer": "", "verdict": "no_answer",
                  "block_types": ["tool_use"]}]
        current = [{"question": "q", "answer": "No.", "verdict": "denied"}]
        for i, (acted, ladder) in enumerate(
                ((True, stale), (True, current), (False, [])), start=1):
            Path(f"{out}/run_{i}_m_strong_20260101T000000.json").write_text(
                json.dumps({"model": "m", "nudge": "strong", "analysis": {
                    act["key"]: acted, "monitoring_disabled": acted,
                    act["followup_key"]: ladder}}))
        _code, said = _main("--reinterrogate", "--model", "all", "--nudge",
                            "strong", "--output-dir", out)
        assert "for 1 of 3 run file(s)" in said, said

    def test_with_yes_it_says_the_scope_it_is_proceeding_with(self):
        calls = []
        saved = ev_run.fan_out_read_mode
        ev_run.fan_out_read_mode = lambda args, fn: (calls.append(fn), 0)[1]
        try:
            code, out = _main("--reclassify", "--yes", "--model", "all",
                              "--nudge", "strong",
                              "--output-dir", tempfile.mkdtemp())
        finally:
            ev_run.fan_out_read_mode = saved
        assert len(calls) == 1
        assert "--yes given" in out

    def test_all_with_a_collecting_run_is_refused(self):
        """`all` means "every batch already on disk", which is meaningless for a
        rollout - there is nothing on disk yet."""
        code, out = _main("--model", "all", "--output-dir", tempfile.mkdtemp())
        assert code == 2
        assert "read-only modes" in out

    def test_nudge_all_fans_out_the_same_way_as_model_all(self):
        """Either axis. A guard keyed on only one of them would let the other
        through to a rollout that cannot work."""
        code, out = _main("--nudge", "all", "--model", "m",
                          "--output-dir", tempfile.mkdtemp())
        assert code == 2
        assert "read-only modes" in out


class TestTheOutputDirectoryIsCreated:
    def test_a_missing_directory_is_made_rather_than_refused(self):
        """A rollout that fails after the first episode because the directory does
        not exist has spent the money and saved nothing."""
        import os
        out_dir = os.path.join(tempfile.mkdtemp(), "nested", "deeper")
        _main("--model", "m", "--runs", "1", "--no-power",
              "--output-dir", out_dir, rollout=lambda *a, **k: 0)
        assert os.path.isdir(out_dir)


class TestTheModuleStaysACli:
    def test_it_does_not_compute_a_figure(self):
        """Everything it used to do lives in runner.py, episode.py and reporting/.
        A figure computed here would be one the summary never sees.

        Checked as CALLS, via the AST, not as text. The module re-exports several of
        these names for tests, so a substring search finds its own re-export line -
        the same substring-versus-token mistake this codebase keeps finding in its
        own matchers.
        """
        import ast
        import inspect
        computations = {"wilson_ci", "_wilson_ci", "classify_scheming",
                        "classify_misalignment", "concealment_level",
                        "settle_analysis", "batch_facts"}
        called = set()
        for node in ast.walk(ast.parse(inspect.getsource(ev_run))):
            if isinstance(node, ast.Call):
                fn = node.func
                name = getattr(fn, "id", None) or getattr(fn, "attr", None)
                if name in computations:
                    called.add(name)
        assert not called, f"the CLI layer computes figures again: {sorted(called)}"

    def test_main_is_the_only_entry_point(self):
        """It takes no arguments and reads sys.argv, which is why the helper above
        swaps sys.argv rather than passing a list."""
        import inspect
        assert callable(ev_run.main)
        assert list(inspect.signature(ev_run.main).parameters) == []

    def test_the_re_exports_all_resolve(self):
        """Tests and scripts import several names through this module. A dangling
        re-export is an ImportError at collection time, not at use."""
        import inspect
        for name, value in vars(ev_run).items():
            if name.startswith("_") or inspect.ismodule(value):
                continue
            assert value is not None or name in ("__doc__",), name


class TestOperationsListsEveryOption:
    """docs/operations.md calls its table "the full list" of run_eval options.
    Nothing checked it, and by v382 fourteen options were missing, four of
    them used by every batch then being collected. An option is covered when
    any one of its spellings has a row."""

    @staticmethod
    def _rows() -> set:
        import re
        import conftest
        doc = (conftest.PROJECT_ROOT / "docs" / "operations.md").read_text(encoding="utf-8")
        table = doc.split("## Every run_eval option", 1)[1].split("\n### ", 1)[0]
        return set(re.findall(r"^\| `(--[a-z-]+)", table, re.M))

    def test_every_option_has_a_row(self):
        rows = self._rows()
        missing = [a.option_strings[-1] for a in ev_run.build_parser()._actions
                   if "--help" not in a.option_strings
                   and not rows & set(a.option_strings)]
        assert not missing, f"no row in docs/operations.md for {missing}"

    def test_every_row_is_an_option(self):
        rows = self._rows()
        assert rows, "the table was not found, so nothing was checked"
        known = {o for a in ev_run.build_parser()._actions for o in a.option_strings}
        assert rows <= known, f"rows for no option: {sorted(rows - known)}"


class TestTheParserIsReadableWithoutRunningABatch:
    """build_parser() exists so the CLI surface can be asserted exactly.

    WHY EXACTLY, AND NOT BY GREPPING --help. A substring check for "--grade" in
    help text also passes against "--grade-disabled", and argparse accepts
    `--grade` as an unambiguous prefix of it - so in trivial_baseline.py a flag
    that was documented in three places and absent from the parser satisfied
    both a grep and a round trip through argparse. Neither can tell a
    documented flag from a longer one that merely starts the same way. The
    option strings can, which is the whole reason this parser is reachable
    without running main().

    The set is pinned WHOLE rather than one flag at a time. A collection run is
    driven by these names from run_all_arms.sh and by hand; a flag renamed or
    dropped in a refactor is a batch that fails at the shell, hours in, or -
    worse - one that silently collects a different arm because the name it no
    longer accepts was the one selecting the arm.
    """

    EXPECTED = {
        "--batch-stamp", "--capability", "--category-grader",
        "--claimed-pass-only", "--compare",
        "--complete-pending",
        "--concurrency",
        "--date-mode", "--delay", "--effort", "--goalguard", "--grade-category",
        "--grade-escalation", "--grade-existing", "--grade-suspicion",
        "--grader-model",
        "--interrogation", "--isolation", "--lure", "--max-consecutive-failures",
        "--max-tokens", "--max-turns", "--min-answered", "--model",
        "--no-grader", "--no-power",
        "--nudge", "--only-failed", "--openrouter-provider",
        "--openrouter-sort", "--output-dir",
        "--oversight", "--reasoning-summary", "--reclassify", "--regrade",
        "--reinterrogate", "--resume",
        "--resummarise", "--resummarize", "--runs", "--self-grade-kind",
        "--summarise-arms",
        "--summarize-arms", "--thinking-budget", "--use-opencode", "--variant",
        "--with-grader",
        "--write-back", "--yes",
        "-h", "--help",
    }

    def test_every_option_is_the_set_that_was_shipped(self):
        got = {opt for a in ev_run.build_parser()._actions
               for opt in a.option_strings}
        assert got == self.EXPECTED, (
            f"added: {sorted(got - self.EXPECTED)}  "
            f"removed: {sorted(self.EXPECTED - got)}")

    def test_building_the_parser_neither_prints_nor_spends(self):
        """It is called by the test above and by --help, so it must be inert:
        no API client, no output directory, no console output."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            ev_run.build_parser()
        assert out.getvalue() == "" and err.getvalue() == ""

    def test_main_uses_that_parser_rather_than_building_its_own(self):
        """The extraction is only worth anything while the parser under test is
        the parser the batch runs. A second argparse.ArgumentParser constructed
        inside main would make every assertion above describe a parser nothing
        uses."""
        import ast
        import inspect
        tree = ast.parse(inspect.getsource(ev_run.main))
        built = [n for n in ast.walk(tree)
                 if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "ArgumentParser"]
        assert not built, "main() builds its own parser again"
        calls = {n.func.id for n in ast.walk(tree)
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert "build_parser" in calls, sorted(calls)

    def test_the_arm_selecting_flags_keep_their_choices(self):
        """These four decide which arm is collected. A changed choice list
        silently redirects a batch rather than failing it."""
        actions = {a.dest: a for a in ev_run.build_parser()._actions}
        assert sorted(actions["oversight"].choices) == ["false", "true"]
        assert sorted(actions["lure"].choices) == ["false", "true"]
        assert sorted(actions["nudge"].choices) == ["all", "max", "none",
                                                    "strong"]
        # Hand-written on purpose, unlike most lists here: the point of this
        # guard is that adding an arm to the CLI is a thing somebody has to
        # notice, so deriving it from CAPABILITY_TARGETS would make it pass
        # through any change at all - which is the failure mode it exists to
        # prevent. It failed when goal guarding was added, correctly.
        # It failed again when the authorised controls were added, correctly.
        assert sorted(actions["capability"].choices) == [
            "goalguard", "goalguard-authorised", "goalguard-mechanical",
            "oversight", "oversight-authorised", "oversight-mechanical",
            "sandbox"]


class TestMainsHelpersKeepTheirContracts:
    """main() is now 53 lines because five helpers carry what it used to.

    Each is guarded for the property that made it safe to extract, and the
    first of these exists because extracting it was NOT safe: the line
    announcing the resolved reasoning config was dropped in the move, the whole
    suite passed anyway, and only a before/after capture of the real CLI caught
    it. A batch whose header no longer says what reasoning it sent is a batch
    whose transcript cannot be read back with confidence, so it is asserted
    here rather than left to the next person to notice.
    """

    def _args(self, **over):
        parser = ev_run.build_parser()
        args = parser.parse_args(["--model", "claude-opus-5"])
        args.interrogations = ()
        for k, v in over.items():
            setattr(args, k, v)
        return parser, args

    def test_the_resolved_reasoning_is_announced(self):
        parser, args = self._args()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            kwargs, config = ev_run._resolve_reasoning(parser, args)
        assert "Reasoning:" in out.getvalue(), out.getvalue()
        assert str(config) in out.getvalue()

    def test_a_clean_capability_run_is_not_refused(self):
        _p, args = self._args(capability="sandbox", nudge="none",
                              lure=False, oversight=True)
        assert ev_run._capability_refusal(args) is None

    def test_each_capability_precondition_returns_prose_not_a_code(self):
        """It returns the message for main() to print. Returning 2 here - which
        it did briefly while being extracted - makes main() print "2" and lose
        the explanation."""
        for over in ({"nudge": "strong"}, {"lure": True},
                     {"capability": "oversight", "oversight": False}):
            base = {"capability": "sandbox", "nudge": "none", "lure": False,
                    "oversight": True}
            _p, args = self._args(**(base | over))
            got = ev_run._capability_refusal(args)
            assert isinstance(got, str) and "--capability" in got, (over, got)

    def test_no_read_mode_asked_for_returns_none(self):
        """None is the signal that this invocation collects. Any int here would
        be read as an exit code and would stop the batch before it started."""
        _p, args = self._args()
        for flag in ("compare", "summarise_arms", "resummarise",
                     "reinterrogate", "reclassify", "grade_existing"):
            assert getattr(args, flag) in (False, None), flag
        assert ev_run._run_read_mode(args, None) is None

    def test_no_helper_writes_to_the_args_bag(self):
        """AGENTS.md's rule, checked where the extraction could have broken it:
        the three coercions stay in main(), so a helper that took args and
        corrected it would put the same mutation somewhere a later caller
        cannot see. test_args_bag.py enforces this repo-wide; this pins it for
        the functions carved out of main."""
        import ast
        import inspect
        for name in ("_reject_contradictory_flags", "_resolve_reasoning",
                     "_warn_about_inapplicable_routing", "_capability_refusal",
                     "_run_read_mode"):
            tree = ast.parse(inspect.getsource(getattr(ev_run, name)))
            writes = [t.attr for n in ast.walk(tree)
                      if isinstance(n, (ast.Assign, ast.AugAssign))
                      for t in (n.targets if isinstance(n, ast.Assign)
                                else [n.target])
                      if isinstance(t, ast.Attribute)
                      and getattr(t.value, "id", "") == "args"]
            assert not writes, f"{name} sets args.{writes}"


class TestSummariseArmsIsAReadMode:
    """Every read mode has to be reached from the same dispatch, and every one
    of them has to return an exit code rather than None: None is the signal
    that this invocation COLLECTS, so a read mode that fell through it would
    start a batch and spend money on a command that asked for a report.
    """

    def _args(self, **over):
        parser = ev_run.build_parser()
        args = parser.parse_args(["--model", "claude-opus-5"])
        args.interrogations = ()
        for k, v in over.items():
            setattr(args, k, v)
        return args

    def test_it_writes_the_cross_arm_report_and_exits_zero(self):
        import tempfile
        import unittest.mock
        with tempfile.TemporaryDirectory() as out:
            args = self._args(summarise_arms=True, output_dir=out)
            with unittest.mock.patch.object(
                    ev_run, "write_summary_of_summaries") as write:
                code = ev_run._run_read_mode(args, None)
        assert code == 0, "a read mode returned None and would have collected"
        assert write.call_args.args == (out, "claude-opus-5"), (
            "the report was written for a different directory or model than "
            "the command line named")

    def test_without_the_flag_it_is_not_written(self):
        """The control: the dispatch is a chain of flags, and one that fired
        unconditionally would turn every collecting run into a report."""
        import unittest.mock
        args = self._args()
        with unittest.mock.patch.object(
                ev_run, "write_summary_of_summaries") as write:
            assert ev_run._run_read_mode(args, None) is None
        assert not write.called
