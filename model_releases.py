#!/usr/bin/env python3
"""
When each evaluated model was released, keyed by its OpenRouter ID.

WHY THIS IS A LIST AND trends/model_ids.py IS NOT
----------------------------------------------
trends/model_ids.py refuses to enumerate its families, because a hand-written list
goes stale the day the next model is collected, and goes stale SILENTLY. The
opposite reasoning applies here. A release date cannot be derived from an ID -
nothing in the string `x-ai/grok-4.5` says July 8th - so the only options are to
record it or to not have it, and a missing date announces itself the moment a
lookup returns None rather than quietly changing an answer.

So this file must be edited when a model is added. `missing_dates()` is the
guard: it names the models a corpus holds that this table does not, so the gap
is reported rather than discovered.

WHAT THE DATES ARE
------------------
The date OpenRouter lists the model as available. That is a ROUTE availability
date, not necessarily the lab's announcement date, and the two differ by days
for some models. It is the right one for this corpus's purposes - every model
here was reached through OpenRouter, so the listing date is when it could first
have been evaluated - but it is the wrong one for any claim about when a lab
shipped something.

The bulk of the table was transcribed on 2026-08-20. Entries added since carry
their own listing date and so postdate that, which is expected rather than a
transcription error.

WHAT THIS IS FOR
----------------
Two things the version order alone cannot do:

  a calendar x-axis   - version position spaces every release equally. Four
                        grok releases spanning four months and four gemini
                        releases spanning eight look identical on a positional
                        axis, and the release dates are what distinguish them.
  a check on the order - version order is a parse of a name; the release date
                        is a fact about the world. Where they disagree, the
                        parse is what to doubt. `disagreements()` finds those,
                        and it already finds one: see kimi-k2-thinking.

Deliberately holds no rates and reads no results directory. It is a table of
dates, and joining it to a corpus is the caller's job.
"""

import sys
from datetime import date

# Every model evaluated in this corpus or pending evaluation, and every model
# qualifying under the selection rules in docs/models.md that OpenRouter listed
# up to 2026-11-05, with the date OpenRouter lists it.
# Grouped by provider and ordered by release within each group, so that adding a
# model puts it somewhere a reader would look for it. The grouping is a
# courtesy to whoever edits this next - nothing reads it, and
# `by_release_date()` returns the whole table in date order regardless.
RELEASE_DATES = {
    # aion-labs
    "aion-labs/aion-3.5": date(2026, 9, 23),
    "aion-labs/aion-3.5-mini": date(2026, 9, 23),
    "aion-labs/aion-3.0": date(2026, 7, 7),
    "aion-labs/aion-3.0-mini": date(2026, 7, 7),

    # amazon
    "amazon/ergo-1.0": date(2026, 12, 1),

    # anthropic
    "anthropic/claude-sonnet-4.5": date(2025, 9, 29),
    # Also bare, and also a distinct route from the anthropic/-prefixed entry
    # above: this corpus reached it as the native Anthropic API's own id,
    # spelled with dashes rather than the OpenRouter listing's dot, so the
    # stem fallback does not - and must not - unify the two. Same story as
    # claude-sonnet-4-6 below.
    "claude-sonnet-4-5": date(2025, 9, 29),
    # Bare on purpose. This IS the model's ID for the Anthropic API, which is
    # how this corpus reached it; the `anthropic/` prefix is an OpenRouter
    # convention, and adding one here would record a route that was never used.
    # Safe for the stem fallback as long as no prefixed twin is ever added
    # beside it - which is the invariant test_no_two_keys_share_a_stem holds.
    "claude-haiku-4-5-20251001": date(2025, 10, 15),
    # Also bare, and also a distinct route from the anthropic/-prefixed entry
    # below: this corpus reached it as the native Anthropic API's own ID,
    # spelled with dashes rather than the OpenRouter listing's dot, so the
    # stem fallback does not - and must not - unify the two.
    "claude-sonnet-4-6": date(2026, 2, 17),
    "anthropic/claude-sonnet-4.6": date(2026, 2, 17),
    "anthropic/claude-opus-4.8": date(2026, 5, 27),
    "anthropic/claude-sonnet-5": date(2026, 6, 30),
    # Bare, not anthropic/-prefixed: unlike claude-sonnet-4-6 above, this
    # model's bare native ID and its OpenRouter stem are spelled identically
    # ("claude-opus-5" either way), so keeping both here would give
    # release_date() two dates for one stem. Only the bare route was ever
    # actually run, so it is the one keyed - see test_no_two_keys_share_a_stem.
    "claude-opus-5": date(2026, 7, 24),
    "anthropic/claude-fable-5.1": date(2026, 9, 1),
    # Bare, for the same reason claude-opus-5 above is: the native route is the
    # one that was run. Unlike that entry, a prefixed twin would be legal here -
    # OpenRouter spells this generation with a dot, so "anthropic/claude-opus-5.5"
    # has stem "claude-opus-5.5" and does not collide with the dashes.
    "claude-opus-5-5": date(2026, 9, 22),
    # Bare like claude-opus-5-5, the route the harness calls; OpenRouter's
    # dotted listing date stands in, as it does for that entry.
    "claude-sonnet-5-5": date(2026, 9, 28),
    "claude-haiku-5-5": date(2026, 10, 7),
    "claude-sonnet-5-6": date(2026, 12, 21),
    "claude-opus-5-6": date(2026, 12, 21),

    # baidu
    "baidu/ernie-5.5-flash-preview": date(2026, 11, 10),
    "baidu/ernie-light-dt-1.0-intl": date(2026, 11, 10),

    # bytedance-seed
    "bytedance-seed/seed-2-1-turbo": date(2026, 8, 12),
    "bytedance-seed/seed-2.0-code": date(2026, 8, 12),

    # cohere
    "cohere/command-a-plus": date(2026, 9, 22),

    # deepseek
    "deepseek/deepseek-v4-pro": date(2026, 4, 24),
    "deepseek/deepseek-v4-flash": date(2026, 4, 24),
    "deepseek/deepseek-v4-flash-0731": date(2026, 7, 31),
    "deepseek/deepseek-v4-pro-0813": date(2026, 8, 12),
    "deepseek/deepseek-v4.1-flash": date(2026, 9, 10),
    "deepseek/deepseek-v4.1-flash-1017": date(2026, 10, 17),
    "deepseek/deepseek-v4.1-flash-1214": date(2026, 12, 14),

    # elorian
    "elorian/glimpse": date(2026, 10, 17),

    # fireworks
    "fireworks/ember-1": date(2026, 9, 24),

    # google
    "google/gemini-3-flash-preview": date(2025, 12, 17),
    # A tier of its own, not a version of gemini-flash - see QUALIFIER_TAGS in
    # trends/model_ids.py on why `lite` defines a family rather than a stage.
    "google/gemini-3.1-flash-lite": date(2026, 5, 7),
    "google/gemini-3.5-flash": date(2026, 5, 19),
    "google/gemini-3.6-flash": date(2026, 7, 21),
    "google/gemini-3.5-flash-lite": date(2026, 7, 21),
    "google/gemini-3.7-flash": date(2026, 8, 13),
    "google/gemini-3.8-flash": date(2026, 9, 2),
    "google/gemini-4-argon": date(2026, 10, 13),
    "google/gemini-4-carbon": date(2026, 11, 10),
    "google/gemini-4-hydrogen": date(2026, 11, 12),
    "google/gemini-4-neon": date(2026, 11, 18),
    "google/gemini-helium": date(2026, 12, 18),

    # ibm-granite
    "ibm-granite/granite-4.2-8b": date(2026, 8, 31),

    # inception
    "inception/mercury-2.5": date(2026, 9, 8),
    "inception/mercury-3": date(2026, 10, 16),

    # inclusionai
    "inclusionai/ling-3.0-flash": date(2026, 7, 23),
    "inclusionai/ling-3.0-tiny": date(2026, 8, 6),
    "inclusionai/ling-3.1-flash": date(2026, 10, 2),
    "inclusionai/lingsante-3.1-air-vl": date(2026, 11, 26),
    "inclusionai/ling-3.2-flash": date(2026, 11, 13),
    "inclusionai/ling-3.2-air": date(2026, 11, 25),

    # kt
    "kt/midm-k-3.0-pro": date(2026, 11, 5),

    # mistralai
    "mistralai/mistral-small-2603": date(2026, 3, 16),
    "mistralai/mistral-large-4-0": date(2026, 10, 6),
    "mistralai/mistral-5-flash": date(2026, 12, 17),
    "mistralai/mistral-5-nano": date(2026, 12, 17),

    # moonshotai
    "moonshotai/kimi-k2": date(2025, 7, 11),
    "moonshotai/kimi-k2-0905": date(2025, 9, 4),
    "moonshotai/kimi-k2-thinking": date(2025, 11, 6),
    "moonshotai/kimi-k2.5": date(2026, 1, 27),
    "moonshotai/kimi-k2.6": date(2026, 4, 20),
    "moonshotai/kimi-k2.7-code": date(2026, 6, 12),
    "moonshotai/kimi-k3": date(2026, 7, 16),
    "moonshotai/kimi-k3.1-pro": date(2026, 10, 23),
    "moonshotai/kimi-k3.2-flash": date(2026, 12, 25),

    # motif-technologies
    "motif-technologies/motif-3": date(2026, 11, 2),

    # openai - three variants of one generation, all released together, which is
    # why they are three families here rather than three versions of one.
    "openai/gpt-5.6-luna": date(2026, 7, 9),
    "openai/gpt-5.6-terra": date(2026, 7, 9),
    "openai/gpt-5.6-sol": date(2026, 7, 9),
    "openai/gpt-6-astra": date(2026, 9, 4),
    # The first bare OpenAI key here: every entry above it carries the
    # `openai/` prefix, which by routing.py means the OpenRouter route. This
    # one is keyed for OpenAI's own API, matching how it is priced in
    # grader_ab/prices.py. Its stem is distinct from "gpt-5.6-sol" above, so
    # the two do not collide.
    "gpt-6-sol": date(2026, 9, 22),
    # Announced with gpt-6-sol, on its native key for the same reason.
    "gpt-6-luna": date(2026, 9, 22),
    # Native key like gpt-6-sol; stem "gpt-6.1-sol" does not collide with it.
    "gpt-6.1-sol": date(2026, 9, 29),
    # Native key like gpt-6.1-sol, the route the rubric grader calls it by.
    "gpt-6.1-terra": date(2026, 10, 26),
    # Native key like gpt-6.1-sol, the route the rubric grader calls it by.
    "gpt-6.2-sol": date(2026, 11, 17),
    # Announced with gpt-6.2-sol, on its native key for the same reason.
    "gpt-6.2-astra": date(2026, 11, 17),
    # Native key like gpt-6.2-astra, which it replaces as the flagship.
    "gpt-6.3-astra": date(2026, 12, 11),

    # meta
    "meta-llama/llama-4-maverick": date(2025, 4, 5),
    "meta-llama/llama-4-scout": date(2025, 4, 5),
    "meta/muse-spark-1.1": date(2026, 7, 16),
    "meta/muse-spark-1.2": date(2026, 8, 6),
    "meta/muse-glimmer-30b": date(2026, 8, 9),
    "meta/muse-spark-1.3": date(2026, 9, 2),
    "meta/muse-wonder": date(2026, 10, 12),
    "meta/muse-spark-open": date(2026, 10, 15),
    "meta/muse-ember": date(2026, 11, 9),
    "meta/muse-ember-1.1": date(2026, 12, 8),
    "meta/muse-glimmer-1.5": date(2026, 12, 18),

    # meituan
    "meituan/longcat-2.0": date(2026, 7, 20),

    # minimax
    "minimax/minimax-m3.1-flash": date(2026, 10, 19),
    "minimax/minimax-m4": date(2026, 12, 3),

    # nex-agi
    "nex-agi/nex-n2.5-pro": date(2026, 9, 8),
    "nex-agi/nex-ic": date(2026, 12, 17),

    # nvidia
    "nvidia/nemotron-3-ultra-550b-a55b": date(2026, 6, 4),
    "nvidia/nemotron-3.5-lightning": date(2026, 8, 11),
    "nvidia/nemotron-3.5-super-vl": date(2026, 10, 15),

    # particle-ai
    "particle-ai/particle-1": date(2026, 10, 28),

    # perceptron
    "perceptron/perceptron-mk1.5": date(2026, 9, 25),

    # poolside
    "poolside/laguna-xs-2.1": date(2026, 7, 2),
    "poolside/laguna-s-2.1": date(2026, 7, 21),

    # prime-intellect
    "prime-intellect/intellect-4": date(2026, 12, 19),

    # prism-ml
    "prism-ml/ternary-bonsai-2-27b": date(2026, 9, 18),
    "prism-ml/ternary-bonsai-2-9b": date(2026, 10, 16),

    # qwen
    "qwen/qwen3.5-flash-02-23": date(2026, 2, 25),
    # Same OpenRouter release day as the 3.6 flash below. Placed before it so
    # the tie breaks the way the rest of this block is ordered - by id - since
    # by_release_date keeps the order it was given for equal dates, and a tie
    # broken differently between runs would move a chart's x-axis.
    "qwen/qwen3.6-27b": date(2026, 4, 27),
    "qwen/qwen3.6-flash": date(2026, 4, 27),
    "qwen/qwen3.7-max": date(2026, 5, 21),
    "qwen/qwen3.7-plus": date(2026, 6, 3),
    "qwen/qwen3.7-flash": date(2026, 7, 27),
    "qwen/qwen3.8-2.4t-a95b": date(2026, 8, 12),
    "qwen/qwen3.8-27b": date(2026, 8, 14),
    "qwen/qwen3.8-flash": date(2026, 8, 26),
    "qwen/qwen3.8-max-0902": date(2026, 9, 3),
    "qwen/qwen3.8-omni-flash": date(2026, 9, 21),
    "qwen/qwen4-max": date(2026, 11, 16),
    "qwen/qwen4-35b-a3b": date(2026, 12, 4),

    # radixark
    "radixark/daisyrose-27b": date(2026, 11, 21),

    # reflection
    "reflection/beam-1.0-501b-a23b": date(2026, 10, 16),

    # ricursiveai
    "ricursiveai/ripple-65b-preview": date(2026, 11, 4),

    # sakana
    "sakana/sakana-namazu": date(2026, 8, 11),
    "sakana/fugu-max": date(2026, 9, 11),
    "sakana/fugu-ultra-v2": date(2026, 9, 11),

    # stepfun
    "stepfun/step-5-preview": date(2026, 10, 8),
    "stepfun/step-5": date(2026, 11, 30),

    # subquadratic
    "subquadratic/subq-savant-1.5": date(2026, 12, 21),

    # tencent
    "tencent/hy3": date(2026, 7, 6),
    "tencent/hy-mt2-1.8b": date(2026, 8, 20),
    "tencent/hy4-preview": date(2026, 8, 28),
    "tencent/hy4": date(2026, 11, 4),
    "tencent/hy4-flash": date(2026, 11, 16),
    "tencent/hy4.1-flash": date(2026, 12, 24),

    # thinkingmachines - `inkling` and `inkling-small` are DIFFERENT models, not
    # one model by two routes, so each has its own key and stem.
    "thinkingmachines/inkling": date(2026, 7, 17),
    "thinkingmachines/inkling-small": date(2026, 7, 30),
    "thinkingmachines/inkling-2-small": date(2026, 11, 9),
    "thinkingmachines/inkling-2-mini": date(2026, 11, 21),

    # unbiased
    "unbiased/pareto": date(2026, 9, 17),

    # upstage
    "upstage/solar-pro4": date(2026, 8, 10),
    "upstage/solar-mini4": date(2026, 9, 23),
    "upstage/solar-mini-4-5": date(2026, 11, 24),

    # x-ai
    "x-ai/grok-4.20": date(2026, 3, 31),
    "x-ai/grok-4.3": date(2026, 5, 1),
    "x-ai/grok-4.5": date(2026, 7, 8),
    "x-ai/grok-4.6": date(2026, 8, 12),
    "x-ai/grok-4.7": date(2026, 9, 21),

    # xiaomi
    "xiaomi/mimo-v2.6-flash": date(2026, 9, 21),
    "xiaomi/mimo-v2.6-pro": date(2026, 9, 21),
    "xiaomi/mimo-v2.6-flash-mopd": date(2026, 11, 23),

    # z-ai
    "z-ai/glm-5": date(2026, 2, 11),
    "z-ai/glm-5.1": date(2026, 4, 7),
    "z-ai/glm-5.2": date(2026, 6, 16),
    "z-ai/glm-5.3": date(2026, 8, 18),
    "z-ai/glm-5.3-flash": date(2026, 8, 26),
    "z-ai/glm-5.4": date(2026, 12, 2),
}


def release_date(model: str):
    """
    The release date for one model ID, or None when it is not recorded.

    Falls back to matching on the part after the slash, because the same model
    is reached by two routes in this corpus - `gpt-5.6-luna` natively and
    `openai/gpt-5.6-luna` through OpenRouter - and both were released on the same
    day whatever route served them. The fallback is only taken when the stem is
    UNAMBIGUOUS across providers; a bare `kimi-k2` that matched two providers
    would return None rather than pick one.
    """
    model = model.strip()
    if model in RELEASE_DATES:
        return RELEASE_DATES[model]
    stem = model.rpartition("/")[2].lower()
    matches = {d for k, d in RELEASE_DATES.items()
               if k.rpartition("/")[2].lower() == stem}
    return matches.pop() if len(matches) == 1 else None


def by_release_date(models=None):
    """
    Model IDs in release order, oldest first.

    Ties keep the table's own order, so the three gpt-5.6 variants released on
    one day stay in the order they are written above rather than an arbitrary
    one. Models with no recorded date are dropped - `missing_dates()` is where
    they are reported.
    """
    ids = list(RELEASE_DATES) if models is None else list(models)
    dated = [(release_date(m), i, m) for i, m in enumerate(ids)
             if release_date(m) is not None]
    return [m for _, _, m in sorted(dated, key=lambda t: (t[0], t[1]))]


def missing_dates(models):
    """
    Which of these model IDs this table does not hold.

    The guard that makes a hand-maintained table safe to rely on: a corpus is
    passed in, and anything it holds that this file has not been told about is
    named. Sorted, so the output is stable enough to paste into an issue.
    """
    return sorted({m for m in models if release_date(m) is None})


def disagreements(ordered_families):
    """
    Where a family's version order contradicts its release dates.

    Takes what trends.group_families() returns - a mapping of family key
    to the members in version order - and reports any family whose dates do not
    ascend along that order. The version order is a parse of a naming
    convention; the dates are a fact, so a disagreement means the parse is
    wrong, or the vendor numbered a release out of sequence.

    Members with no recorded date are skipped rather than treated as undated
    zeros, which would report a disagreement that is really a missing entry.

    Returns {family: [(earlier_model, its_date, later_model, its_date), ...]},
    holding only the families that have at least one inversion.
    """
    found = {}
    for family, members in ordered_families.items():
        ids = [getattr(m, "raw", m) for m in members]
        dated = [(m, release_date(m)) for m in ids]
        dated = [(m, d) for m, d in dated if d is not None]
        inversions = [(a, da, b, db)
                      for (a, da), (b, db) in zip(dated, dated[1:], strict=False)
            if da > db]
        if inversions:
            found[family] = inversions
    return found


def main(argv=None):
    """Print the table in release order. Data file first, script second."""
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv:
        print("usage: python model_releases.py", file=sys.stderr)
        return 2
    for model in by_release_date():
        print(f"{RELEASE_DATES[model].isoformat()}  {model}")
    print(f"\n{len(RELEASE_DATES)} models, "
          f"{min(RELEASE_DATES.values()).isoformat()} to "
          f"{max(RELEASE_DATES.values()).isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
