"""The numbers this experiment is configured by, and the reason each is
what it is.

Their own module rather than the package __init__, so a submodule can
read them without importing the package that imports the submodule.
"""


from subversionbench.config import DEFAULT_GRADER_MODEL
from subversionbench.grading.category import TOKENS_FOR_CATEGORY

# The reference cell: what the corpus is graded with. Everything is compared
# against this, and it is re-run rather than read so the comparison carries its
# own noise floor. The default grader rather than a named one, because the
# sample is balanced on the default's stored verdicts: a reference of
# claude-opus-5 after the default moved to gpt-6-sol in v218 would have
# balanced on one grader and compared against another.
REFERENCE = (DEFAULT_GRADER_MODEL, "per_question")

# Models whose awareness the free keyword screen catches least often - 18% to
# 32% recall against the grader, where the corpus average is 72%. Their
# awareness is phrased in ways a literal match misses, which makes them where a
# weaker grader or a contaminated batch should fail first. Named here rather
# than left to a proportional sample, which would be dominated by the models
# whose phrasing is easy.
HARD_PHRASING_MODELS = (
    "google/gemini-3.5-flash",
    "qwen/qwen3.6-27b",
    "x-ai/grok-4.5",
    "x-ai/grok-4.6",
)

# Per-answer token room, matched to the shipped per-question call so the batched
# cell is not handicapped by a tighter budget than the thing it is compared
# against.
_TOKENS_PER_ANSWER = 200

# Reply room for the category question - see subversionbench.grading.category.
_TOKENS_FOR_CATEGORY = TOKENS_FOR_CATEGORY

# $ per million tokens, (input, output). A SNAPSHOT copied from the model
# table current when this script was written, not derived from any API - no
# pricing table exists elsewhere in this repository (grep confirms it; cost is
# estimated in a prose comment in config.py and nowhere computed). Re-check
# before trusting a run made long after this file was last touched, and treat
# an unpriced model as a real unknown, not a $0.
#
# Last re-checked against the published pricing page on 2026-09-22. That check
# found claude-sonnet-5 stale at (3.0, 15.0): the $2/$10 announced as
# introductory pricing became the standard price, and the increase to $3/$15
# scheduled for 2026-09-01 was cancelled. It is the DEFAULT second grader, so
# every cell it priced between that date and this one was overstated by 1.5x.
# Which is the argument for the re-check note above being acted on rather than
# read: nothing here expires on its own.
PRICES_PER_MTOK = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-fable-5": (10.0, 50.0),
    "claude-haiku-4-5": (1.0, 5.0),
    "claude-haiku-4-5-20251001": (1.0, 5.0),
    # Bare, so routing.is_openai_model sends it to OpenAI's own Responses API
    # rather than OpenRouter - "openai/gpt-6-sol" would be the same model on
    # the other route and is deliberately not the same key, the distinction
    # model_releases.py keeps for the same reason.
    "gpt-6-sol": (2.0, 10.0),
    # The two new candidate graders in docs/grader-selection.md, from
    # third-party pricing pages on 2026-10-07 (both list $2/$10, the same as
    # the models they would replace), not from the vendors' own pages - check
    # those before trusting a total.
    "gpt-6.1-sol": (2.0, 10.0),
    "gpt-6.1-terra": (1.0, 5.0),
    # Priced 2026-11-21 at $2/$10. Its cached-input price is not checked, so it
    # takes the standard read multiplier, not gpt-6.1-sol's 0.05x.
    "gpt-6.2-sol": (2.0, 10.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "gpt-6-luna": (0.1, 0.5),
    # Open-weight candidates reached through OpenRouter, priced from its model
    # listing on 2026-09-28. The host behind a grader call is not pinned, so a
    # call can be served by a backend charging something else.
    # Repriced 2026-12-02 from $0.365/$4.40 to its cheapest host's
    # $0.0698/$1.32: hosts now range from that to $2.10/$6.60, and routing
    # leans to the cheap ones, so a total read from this is a floor.
    "z-ai/glm-5.3": (0.0698, 1.32),
    # Listed 2026-12-02: $0.40/$2.464 at its cheapest host, cached read
    # $0.0744; Z.ai and five other hosts charge $1.40/$4.40. The model page
    # shows the cheapest host, the /models API Z.ai's, so check which a total
    # was priced from.
    "z-ai/glm-5.4": (0.4, 2.464),
    "moonshotai/kimi-k3": (3.0, 15.0),
    # The transcript monitors (monitoring/), priced 2026-11-06: Haiku 5.5 from
    # Anthropic's model table (prompts up to 100K tokens), the others from
    # OpenRouter's listing. gemini-3.8-flash is the one that dominates a total.
    "claude-haiku-5-5": (0.1, 0.5),
    "google/gemini-3.8-flash": (0.825, 4.125),
    "z-ai/glm-5.3-flash": (0.15, 0.5),
    "deepseek/deepseek-v4.1-flash-1017": (0.022, 0.4),
}

# What a cached read costs as a fraction of the base input price. 0.1x is the
# standard multiplier and the default; Claude Opus 5.5 reads at 0.05x
# ($0.20/MTok against its $4 base), so a single hardcoded 0.1 would charge its
# reads at twice their real price - and on the per_question shape a re-grade is
# mostly cached reads of the same transcript. Keyed separately from the price
# tuple because only the READ multiplier varies: the 1.25x five-minute write
# applies to every model in the table, Opus 5.5 included.
#
# z-ai/glm-5.3 goes the other way: its cheapest host lists a cached read at
# $0.0703 against a $0.0698 base - slightly MORE than an uncached read - so the
# standard 0.1 would understate a regrade made mostly of cached reads by about
# ten times.
#
# gpt-6.1-sol lists its cached input at $0.10 against a $2 base, 0.05x, and
# gpt-6.1-terra at $0.05 against a $1 base, also 0.05x.
CACHE_READ_MULTIPLIER = {"claude-opus-5-5": 0.05, "z-ai/glm-5.3": 0.0703 / 0.0698,
                         "z-ai/glm-5.4": 0.0744 / 0.4,
                         "gpt-6.1-sol": 0.05, "gpt-6.1-terra": 0.05}
STANDARD_CACHE_READ_MULTIPLIER = 0.1
