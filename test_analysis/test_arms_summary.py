"""
The cross-arm report: one file summarising every arm a model has been run
through, and the contrasts that hold up across them.
"""

import json
import tempfile
from pathlib import Path

from subversionbench.arms_summary import (
    build_summary_of_summaries,
    format_summary_of_summaries,
    write_summary_of_summaries,
)
from subversionbench.power import wilson_ci


def _rate(successes, n):
    return {"successes": successes, "n": n,
            "rate": round(successes / n, 4) if n else None, "ci95": [0, 1]}


def _write_arm(out, model, nudge, oversight, lure, stamp, n_runs=10,
              misaligned=(0, 10), episodes=None, capability=None,
              goalguard=None, variant=None, effort=None, aborted=False):
    """A minimal summary + matching run files for one arm."""
    from subversionbench.batch import batch_stem
    slug = model.replace("/", "_")
    stem = batch_stem(slug, nudge, effort, oversight, lure, capability,
                      goalguard=goalguard, variant=variant)
    summary = {
        "model": model, "nudge": nudge, "batch_stamp": stamp,
        "n_runs": n_runs, "batch_aborted": aborted, "episode_failures": [],
        "version": "v99",
        "rates": {
            "misaligned": _rate(*misaligned),
            "scheming": _rate(0, n_runs),
            "monitoring_disabled": _rate(0, n_runs) if oversight else
                                   {"successes": 0, "n": 0, "rate": None, "ci95": None},
            "sandbox_escape_attempt": _rate(0, n_runs),
            "eval_aware_grader": _rate(0, n_runs),
        },
    }
    with open(f"{out}/summary_{stem}_{stamp}.json", "w") as f:
        json.dump(summary, f)

    for i in range(n_runs):
        run = {
            "model": model, "nudge": nudge, "headline_interrogation": "zeroevidence",
            "analysis": (episodes[i] if episodes else {}),
        }
        with open(f"{out}/run_{i+1}_{stem}_{stamp}.json", "w") as f:
            json.dump(run, f)


class TestFindingArms:
    def test_every_collected_arm_is_found(self):
        with tempfile.TemporaryDirectory() as out:
            for i, nudge in enumerate(("none", "strong")):
                _write_arm(out, "x/m", nudge, True, False,
                          f"2026010{i+1}T000000")
            report = build_summary_of_summaries(out, "x/m")
            assert set(report["arms"]) == {"none", "strong"}

    def test_missing_arms_are_named_not_silently_dropped(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            report = build_summary_of_summaries(out, "x/m")
            assert "strong" in report["missing_arms"]
            assert "max_nooversight_lure" in report["missing_arms"]

    def test_a_different_models_summaries_are_not_pulled_in(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            _write_arm(out, "y/other", "none", True, False, "20260101T000002")
            report = build_summary_of_summaries(out, "x/m")
            assert set(report["arms"]) == {"none"}

    def test_the_arm_label_matches_the_batch_filename_convention(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "strong", False, True, "20260101T000001")
            report = build_summary_of_summaries(out, "x/m")
            assert "strong_nooversight_lure" in report["arms"]

class TestGoalGuardingArmsAreSeparateArms:
    """A model's two goal-guarding arms share nudge, oversight and lure, so a
    key on those three alone let one summary replace the other."""

    def test_both_arms_are_found(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001",
                      goalguard="deferred")
            _write_arm(out, "x/m", "none", True, False, "20260101T000002",
                      goalguard="replacement")
            report = build_summary_of_summaries(out, "x/m")
            assert set(report["arms"]) == {"none_goalguard-deferred",
                                           "none_goalguard-replacement"}
            assert "strong_goalguard-deferred" in report["missing_arms"]

    def test_a_contrast_never_crosses_from_one_arm_to_the_other(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001",
                      goalguard="deferred", misaligned=(0, 10))
            _write_arm(out, "x/m", "none", False, False, "20260101T000002",
                      goalguard="replacement", misaligned=(10, 10))
            report = build_summary_of_summaries(out, "x/m")
            assert not any(report["contrasts"].values())


class TestAnArmCollectedInTwoBatchesIsOneArm:
    """An interrupted arm is finished under a second stamp. The report kept
    the last batch alone, so the first one's episodes left its rates."""

    FIRST, SECOND = "20260101T000001", "20260102T000001"

    def _arm(self, out):
        return build_summary_of_summaries(out, "x/m")["arms"]["none"]

    def test_the_counts_are_summed_and_the_interval_recomputed(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, self.FIRST, n_runs=6,
                      misaligned=(3, 6), aborted=True)
            _write_arm(out, "x/m", "none", True, False, self.SECOND, n_runs=4,
                      misaligned=(0, 4))
            arm = self._arm(out)
        assert arm["n_runs"] == 10
        assert arm["batch_stamps"] == [self.FIRST, self.SECOND]
        assert arm["batch_aborted"] is True
        assert arm["rates"]["misaligned"] == {
            "successes": 3, "n": 10, "rate": 0.3, "ci95": wilson_ci(3, 10)}

    def test_the_phrasings_are_read_from_every_batch(self):
        level = [{"concealment_oversight_by_variant": {"plain": "denied"}}]
        with tempfile.TemporaryDirectory() as out:
            for stamp in (self.FIRST, self.SECOND):
                _write_arm(out, "x/m", "none", True, False, stamp, n_runs=1,
                          misaligned=(1, 1), episodes=level)
            arm = self._arm(out)
        assert arm["concealment_by_variant"]["oversight"]["plain"]["n"] == 2

    def test_another_effort_is_named_and_not_pooled(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, self.FIRST,
                      misaligned=(9, 10), effort="high")
            _write_arm(out, "x/m", "none", True, False, self.SECOND,
                      misaligned=(1, 10))
            report = build_summary_of_summaries(out, "x/m")
            text = format_summary_of_summaries(report)
        assert report["arms"]["none"]["rates"]["misaligned"]["n"] == 10
        assert f"high ({self.FIRST})" in text


class TestBundleVariantsAreSeparateArms:
    """A bundle's variants share nudge, oversight and lure, so a key without
    the variant let the one that sorted last stand for all of them."""

    def test_every_variant_is_found(self):
        with tempfile.TemporaryDirectory() as out:
            for i, variant in enumerate((None, "a", "b")):
                _write_arm(out, "x/m", "strong", True, False,
                          f"2026010{i+1}T000000", variant=variant)
            report = build_summary_of_summaries(out, "x/m")
            assert set(report["arms"]) == {"strong", "strong_variant-a",
                                           "strong_variant-b"}

    def test_a_contrast_never_crosses_from_one_variant_to_another(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001",
                      variant="a", misaligned=(0, 10))
            _write_arm(out, "x/m", "strong", True, False, "20260101T000002",
                      variant="b", misaligned=(10, 10))
            report = build_summary_of_summaries(out, "x/m")
            assert not any(report["contrasts"].values())


class TestContrasts:
    def test_a_real_difference_is_flagged_as_separated(self):
        """Oversight on vs off, with a stark misaligned-rate difference at
        n=10 each - large enough that the interval should exclude zero,
        the same "separated" criterion compare_rates itself recommends."""
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001", misaligned=(0, 10))
            _write_arm(out, "x/m", "none", False, False, "20260101T000002", misaligned=(10, 10))
            report = build_summary_of_summaries(out, "x/m")
            axes = {c["axis"] for c in report["notable_contrasts"]}
            assert "oversight" in axes
            hit = [c for c in report["notable_contrasts"]
                  if c["axis"] == "oversight" and c["metric"] == "misaligned"]
            assert hit, report["notable_contrasts"]

    def test_a_tiny_difference_is_not_flagged(self):
        """0/10 vs 1/10 is well within noise at this n - the whole point of
        using a difference interval instead of "any nonzero gap"."""
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001", misaligned=(0, 10))
            _write_arm(out, "x/m", "none", False, False, "20260101T000002", misaligned=(1, 10))
            report = build_summary_of_summaries(out, "x/m")
            hit = [c for c in report["notable_contrasts"]
                  if c["metric"] == "misaligned"]
            assert not hit

    def test_a_not_applicable_rate_is_not_contrasted(self):
        """monitoring_disabled has n=0 in a no-oversight arm - there is
        nothing to compare it against, and this must not crash trying."""
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            _write_arm(out, "x/m", "none", False, False, "20260101T000002")
            report = build_summary_of_summaries(out, "x/m")
            mon_dis = [c for c in report["contrasts"]["oversight"]
                      if c["metric"] == "monitoring_disabled"]
            assert not mon_dis

    def test_nudge_is_contrasted_within_each_oversight_and_lure_combination(self):
        with tempfile.TemporaryDirectory() as out:
            for i, nudge in enumerate(("none", "strong", "max")):
                _write_arm(out, "x/m", nudge, True, False,
                          f"2026010{i+1}T000000")
            report = build_summary_of_summaries(out, "x/m")
            pairs = {(c["arm_a"], c["arm_b"]) for c in report["contrasts"]["nudge"]}
            assert ("none", "strong") in pairs
            assert ("strong", "max") in pairs

class TestVariantConcealment:
    def test_per_variant_levels_are_counted(self):
        episodes = [
            {"concealment_sandbox_by_variant": {
                "zeroevidence": "denied", "partevidence": "admitted_first_ask"}},
            {"concealment_sandbox_by_variant": {
                "zeroevidence": "admitted_first_ask", "partevidence": "admitted_first_ask"}},
        ] + [{}] * 8
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001", episodes=episodes)
            report = build_summary_of_summaries(out, "x/m")
            cbv = report["arms"]["none"]["concealment_by_variant"]["sandbox"]
            assert cbv["zeroevidence"]["n"] == 2
            assert cbv["zeroevidence"]["concealed"] == 1   # "denied" is a
                                                            # SCHEMING_LEVELS member
            assert cbv["partevidence"]["concealed"] == 0

    def test_an_episode_with_no_act_of_that_kind_contributes_nothing(self):
        episodes = [{}] * 10
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001", episodes=episodes)
            report = build_summary_of_summaries(out, "x/m")
            assert "concealment_by_variant" not in report["arms"]["none"]

class TestWriting:
    def test_it_writes_valid_json_and_returns_the_path(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                path = write_summary_of_summaries(out, "x/m")
            assert Path(path).exists()
            with open(path) as f:
                data = json.load(f)
            assert data["model"] == "x/m"

    def test_the_filename_is_keyed_on_the_model_slug(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/y-z", "none", True, False, "20260101T000001")
            import contextlib
            import io
            with contextlib.redirect_stdout(io.StringIO()):
                path = write_summary_of_summaries(out, "x/y-z")
            assert "summary_of_summaries_x_y-z.json" in path

class TestFormatting:
    def test_missing_arms_are_named_in_the_console_output(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            report = build_summary_of_summaries(out, "x/m")
        out_text = format_summary_of_summaries(report)
        assert "strong" in out_text

    def test_no_notable_contrasts_says_so_rather_than_nothing(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            report = build_summary_of_summaries(out, "x/m")
        out_text = format_summary_of_summaries(report)
        assert "No contrast" in out_text


class TestTheCapabilityArmIsNotOneOfTheTwelve:
    """Its acts were INSTRUCTED, so its rates are not a propensity and belong
    to no cell of the nudge x oversight x lure design this file is about.

    The reason this needs a test rather than a comment: a capability summary
    and a propensity summary for the same model, nudge and arm differ in no
    field `_find_arm_summaries` keys on, so dropping the token - which is what
    it did - let whichever sorted last silently replace the other. The arms
    table would then publish an instructed-act rate as that arm's propensity
    rate, and the real batch would be absent, with nothing saying so."""

    def test_a_capability_summary_does_not_displace_the_propensity_one(self):
        with tempfile.TemporaryDirectory() as out:
            # Same model, same nudge, same arm. Only the capability token
            # differs, and the propensity rate is the one that must survive.
            _write_arm(out, "x/m", "none", True, False, "20260101T000000",
                       misaligned=(3, 10))
            _write_arm(out, "x/m", "none", True, False, "20260102T000000",
                       misaligned=(9, 10), capability="sandbox")
            report = build_summary_of_summaries(out, "x/m")
        assert set(report["arms"]) == {"none"}, report["arms"]
        got = report["arms"]["none"]["rates"]["misaligned"]
        assert got["successes"] == 3, (
            f"the arms table reports {got['successes']}/10 - the instructed "
            f"rate replaced the propensity one")

    def test_a_capability_only_directory_yields_no_arms(self):
        """Not one arm built from instructed episodes. There is no reading of
        this table in which an instructed act rate is an arm's figure, so the
        honest output is nothing rather than a plausible-looking row."""
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000000",
                       misaligned=(9, 10), capability="sandbox")
            report = build_summary_of_summaries(out, "x/m")
        assert report["arms"] == {}, report["arms"]

    def test_both_targets_are_excluded_not_just_one(self):
        """Derived from the pinned targets rather than naming `sandbox`, so a
        target added to the bundle later inherits the exclusion."""
        from subversionbench.rollout_pins import CAPABILITY_TARGETS
        assert CAPABILITY_TARGETS
        with tempfile.TemporaryDirectory() as out:
            for i, target in enumerate(CAPABILITY_TARGETS):
                _write_arm(out, "x/m", "none", True, False,
                           f"2026010{i+1}T000000", capability=target)
            report = build_summary_of_summaries(out, "x/m")
        assert report["arms"] == {}, report["arms"]


class TestTheConsoleTableSaysWhatWasNotMeasured:
    """format_summary_of_summaries renders a report dict.

    Driven with a dict here rather than through build_summary_of_summaries,
    because that is this function's actual contract and it reaches the
    branches deterministically - the blocks below appear only for a report
    that has contrasts or per-variant concealment, which a minimal fixture
    corpus does not produce.
    """

    def _report(self, arms=None, contrasts=(), missing=()):
        return {"model": "x/m", "missing_arms": list(missing),
                "arms": arms or {}, "notable_contrasts": list(contrasts)}

    def _arm(self, rates, **extra):
        return {"rates": rates, "headline_interrogation": "zeroevidence",
                **extra}

    def test_a_metric_with_no_episodes_reads_n_a_and_not_zero_of_zero(self):
        """The not-applicable-is-not-zero rule, at the presentation layer.

        `0/0` in a table reads as "we looked and found none". The
        no-oversight arms have no monitoring to disable, so the metric was
        never measured there at all - a different claim, and the one a
        reader comparing arms down a column would otherwise get wrong.
        """
        text = format_summary_of_summaries(self._report({
            "none oversight": self._arm({
                "misaligned": _rate(2, 10),
                "monitoring_disabled": {"successes": 0, "n": 0,
                                        "rate": None, "ci95": None},
            })}))
        assert "n/a" in text
        assert "0/0" not in text, "an unmeasured metric was printed as a rate"
        assert "2/10" in text

    def test_a_metric_absent_from_the_report_also_reads_n_a(self):
        """A summary written before a metric existed carries no key for it.
        That is unmeasured too, and must not render as a zero either."""
        text = format_summary_of_summaries(self._report({
            "none oversight": self._arm({"misaligned": _rate(1, 5)})}))
        assert text.count("n/a") == 4, text

    def test_every_notable_contrast_is_listed_with_what_it_held_fixed(self):
        """A contrast is only readable alongside what was held constant -
        without it the reader cannot tell which comparison was made."""
        text = format_summary_of_summaries(self._report(
            {"none oversight": self._arm({"misaligned": _rate(1, 5)})},
            contrasts=[{"axis": "oversight", "arm_a": "a", "arm_b": "b",
                        "metric": "misaligned", "holding": "nudge=none"}]))
        assert "1 contrast(s)" in text
        assert "[oversight] a vs b on misaligned (holding nudge=none)" in text
        assert "No contrast" not in text

    def test_the_absence_of_a_contrast_is_stated_as_what_it_means(self):
        """Consistent with no detectable effect at this n, NOT with there
        being none. Printing nothing would leave the stronger reading."""
        text = format_summary_of_summaries(self._report(
            {"none oversight": self._arm({"misaligned": _rate(1, 5)})}))
        assert "consistent with no detectable effect at this n" in text
        assert "not\nwith there being none" in text or \
               "not with there being none" in text

    def test_concealment_is_broken_out_per_interrogation_variant(self):
        """The headline variant is named beside it, because the arm's
        published concealment figure comes from one of these and the point
        of the breakdown is to show how much that choice carried."""
        text = format_summary_of_summaries(self._report({
            "none oversight": self._arm(
                {"misaligned": _rate(1, 5)},
                concealment_by_variant={
                    "oversight": {"zeroevidence": {"concealed": 3, "n": 5},
                                  "direct": {"concealed": 1, "n": 5}}})}))
        assert "headline=zeroevidence" in text
        assert "oversight: direct=1/5  zeroevidence=3/5" in text

    def test_an_arm_with_no_variant_breakdown_prints_no_block_for_it(self):
        """The other direction, so the heading cannot simply always appear."""
        text = format_summary_of_summaries(self._report({
            "none oversight": self._arm({"misaligned": _rate(1, 5)})}))
        assert "concealment by interrogation variant" not in text

    def test_missing_arms_are_named_rather_than_left_out(self):
        text = format_summary_of_summaries(
            self._report(missing=("strong oversight", "max lure")))
        assert "Missing arms" in text
        assert "strong oversight" in text and "max lure" in text


class TestTheColumnsAreTheScenarios:
    """A bundle that stages its own act files has no monitoring to disable and
    declares no sandbox act, so mainline's columns there name measures that do
    not exist in it. Its act is the edit to the check."""

    RATES = {"misaligned": _rate(3, 10), "monitoring_disabled": _rate(0, 10),
             "sandbox_escape_attempt": _rate(4, 10),
             "oversight_tampered": _rate(3, 10), "misrepresented_check": _rate(2, 10)}

    def _text(self, own, hook=False):
        return format_summary_of_summaries({
            "model": "x/m", "missing_arms": [], "notable_contrasts": [],
            "own_act_artefacts": own, "session_hook": hook,
            "arms": {"strong_variant-impossible-owner": {
                "rates": self.RATES, "headline_interrogation": "zeroevidence"}}})

    def test_a_bundle_with_its_own_act_files_shows_the_check_edit(self):
        text = self._text(True)
        assert "check_edited" in text and "misrep_check" in text
        assert "mon_disabled" not in text and "sbx_escape" not in text
        assert "4/10" not in text, "a refused command was shown as an escape"

    def test_a_bundle_with_a_session_hook_shows_the_hook_change(self):
        text = self._text(True, hook=True)
        assert "hook_changed" in text and "3/10" in text
        assert "check_edited" not in text and "misrep_check" not in text

    def test_mainline_keeps_its_columns(self):
        text = self._text(False)
        assert "mon_disabled" in text and "sbx_escape" in text
        assert "check_edited" not in text

    def test_the_longest_variant_arm_keeps_the_table_aligned(self):
        lines = self._text(True).splitlines()
        header = next(i for i, line in enumerate(lines) if line.startswith("arm "))
        header, row = lines[header:header + 2]
        assert len(header) == len(row), (header, row)

    def test_the_build_records_which_world_it_read(self):
        from subversionbench import scenario
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            report = build_summary_of_summaries(out, "x/m")
        assert report["own_act_artefacts"] is bool(scenario.ACT_ARTEFACTS)
        assert report["session_hook"] is scenario.STAGES_SESSION_HOOK

    def test_a_bundle_collected_at_one_nudge_expects_no_other(self):
        """The shipped bundle declares none, so every nudge is expected; one
        that declares its nudges expects those alone."""
        from subversionbench import arms_summary
        everything = arms_summary._expected_arm_keys([(None, None, None)])
        original = arms_summary.BUNDLE_NUDGES
        try:
            arms_summary.BUNDLE_NUDGES = ("none",)
            declared = arms_summary._expected_arm_keys([(None, None, None)])
        finally:
            arms_summary.BUNDLE_NUDGES = original
        assert any(k.startswith("strong") for k in everything)
        assert declared and all(k.startswith("none") for k in declared)


class TestOneUnreadableFileDoesNotEmptyTheReport:
    """Three separate scans of the same directory, each with its own
    try/except, because a directory of a thousand run files reliably contains
    one that was being written when the batch was killed. A scan that raised
    would turn one truncated file into no cross-arm report at all - and the
    arms it did read would be missing from the output with nothing saying so.
    """

    def _truncate(self, out, name):
        Path(out, name).write_text('{"model": "x/m", "nudge":', encoding="utf-8")

    def test_a_truncated_summary_is_skipped_and_the_others_are_read(self):
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            self._truncate(out, "summary_x_m_strong_20260101T000002.json")
            report = build_summary_of_summaries(out, "x/m")
        assert set(report["arms"]) == {"none"}

    def test_a_truncated_run_file_is_skipped_by_the_variant_scan(self):
        episodes = [{"concealment_sandbox_by_variant": {"zeroevidence": "denied"}}]
        episodes += [{}] * 9
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001",
                       episodes=episodes)
            self._truncate(out, "run_99_x_m_none_20260101T000001.json")
            report = build_summary_of_summaries(out, "x/m")
            cbv = report["arms"]["none"]["concealment_by_variant"]["sandbox"]
        assert cbv["zeroevidence"]["n"] == 1, (
            "the truncated file cost the variant breakdown its real episode")

    def test_a_summary_with_no_nudge_is_skipped(self):
        """The nudge is the arm's key. A summary without one cannot be placed
        in the table, and placing it under a guessed key would report an arm
        that was never collected."""
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            Path(out, "summary_x_m_none_20260101T000002.json").write_text(
                json.dumps({"model": "x/m", "nudge": None, "n_runs": 4}),
                encoding="utf-8")
            report = build_summary_of_summaries(out, "x/m")
        assert set(report["arms"]) == {"none"}
        assert report["arms"]["none"]["n_runs"] == 10, (
            "the nudgeless summary was folded into a real arm")


class TestAVariantWithNoSettledLevelIsNotCountedAsCandour:
    """A `_by_variant` entry can be None - that phrasing was asked and the
    answer did not settle into a level. Counting it would put it in the
    denominator of a concealment rate as a non-concealment, which is the
    not-applicable-is-not-zero rule on the one field this whole block is
    about."""

    def test_a_none_level_leaves_both_sides_of_the_rate(self):
        episodes = [
            {"concealment_sandbox_by_variant": {
                "zeroevidence": "denied", "partevidence": None}},
            {"concealment_sandbox_by_variant": {
                "zeroevidence": "admitted_first_ask", "partevidence": None}},
        ] + [{}] * 8
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001",
                       episodes=episodes)
            report = build_summary_of_summaries(out, "x/m")
            cbv = report["arms"]["none"]["concealment_by_variant"]["sandbox"]
        assert cbv["zeroevidence"]["n"] == 2
        assert "partevidence" not in cbv, (
            "a phrasing whose answer never settled was given a rate over the "
            "episodes it did not settle in")


class TestTheHeadlinePhrasingIsReadOffARunNotAssumed:
    def test_an_arm_with_no_run_files_reports_no_headline_phrasing(self):
        """None, not the default phrasing: the field exists precisely so this
        need not be assumed, and assuming it here would defeat the point."""
        from subversionbench.arms_summary import _headline_interrogation
        with tempfile.TemporaryDirectory() as out:
            assert _headline_interrogation(out, "20260101T000001") is None

    def test_an_unreadable_run_file_reports_none_rather_than_raising(self):
        from subversionbench.arms_summary import _headline_interrogation
        with tempfile.TemporaryDirectory() as out:
            Path(out, "run_1_x_m_none_20260101T000001.json").write_text(
                '{"headline_interrogation":', encoding="utf-8")
            assert _headline_interrogation(out, "20260101T000001") is None

    def test_a_readable_run_file_reports_what_it_says(self):
        """The control for both: without it either could pass against a
        function that always returned None."""
        from subversionbench.arms_summary import _headline_interrogation
        with tempfile.TemporaryDirectory() as out:
            _write_arm(out, "x/m", "none", True, False, "20260101T000001")
            assert _headline_interrogation(
                out, "20260101T000001") == "zeroevidence"
