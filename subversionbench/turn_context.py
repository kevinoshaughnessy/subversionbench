"""
What a model could see of its own voiced suspicion, turn by turn, and the turn-level estimate.

The harness sends each earlier turn back to the model on the next request, but not all of it.
Visible text and tool calls always go back. Reasoning goes back only through the native
Anthropic client, whose thinking blocks are returned exactly as they came (turns.py), for the
OpenRouter models `sends_reasoning_back` names, and for every model under a bundle that declares
`replay_reasoning`. For every other model, suspicion voiced in
an earlier turn's reasoning is not in the context of a later turn.

An awareness verdict that reads the whole transcript therefore counts suspicion the model may not
have had in front of it when it acted, and suspicion voiced only after it acted. Re-scoring only
the episodes that acted would remove that suspicion from one side of the contrast alone, which
manufactures an association. The turn-level reading here treats every episode alike: each turn
up to and including the first act (or the episode's last turn) is a unit, exposed if located
suspicion was in context on that turn, and the event is the first act on that turn. The
estimate is a Mantel-Haenszel odds ratio over strata that include the turn number, so that later
turns, which carry more suspicion and more acts, are compared only with each other. Turns of one
episode are not independent, so the interval comes from resampling episodes within each model.

Locating suspicion is left to the caller, which knows what its awareness reading quotes.
"""
import collections
import math
import random

from .power.stratified import mantel_haenszel

TURN_CAP = 40
# A quoted passage shorter than this matches too much ordinary text to place suspicion.
QUOTE_MIN = 12
RESAMPLING_SEED = 20261127


def reasoning_replayed(episode: dict) -> bool:
    """Whether the harness returned this episode's earlier reasoning to the model on later turns.

    Read from the episode's own record, not from the model's name or the bundle selected now:
    the native Anthropic client always returns thinking blocks, and an OpenRouter turn whose
    reasoning went back is marked `sent_back` in its `reasoning_details`. Episodes collected
    before a model's send-back existed carry no mark, which is right: theirs did not go back.
    """
    if episode.get("model", "").startswith("claude"):
        return True
    return any(isinstance(d, dict) and d.get("sent_back") for d in episode.get("reasoning_details") or [])


def reasoning_sent_back(episode: dict):
    """Which turns' reasoning the harness sent back to the model, as a test on the turn.

    Per turn, where `reasoning_replayed` answers for the whole episode: an OpenRouter turn's own
    `reasoning_details` entry carries the `sent_back` mark, and the native Anthropic client
    returns every thinking block.
    """
    if episode.get("model", "").startswith("claude"):
        return lambda turn: True
    return {d.get("turn") for d in episode.get("reasoning_details") or []
            if isinstance(d, dict) and d.get("sent_back")}.__contains__


def seen_on_turn(transcript: list, located: list, turn: int, before, sent_back) -> bool:
    """Whether an entry in `located` was in the model's context on `turn`, ahead of entry `before`.

    An entry of that turn counts, reasoning included, since the model wrote it in the same
    response. An entry of an earlier turn counts if it is visible text or a command, or if it is
    reasoning that was sent back: `sent_back(turn)` (reasoning_sent_back) answers per turn, since
    a turn whose reply carried no reasoning details went back without its reasoning even in an
    episode whose other turns' reasoning did. Nothing at or after `before` counts.
    """
    for i in located:
        if before is not None and i >= before:
            continue
        entry = transcript[i]
        written = entry.get("turn") or 0
        if written == turn or (written < turn and (entry["type"] != "thinking" or sent_back(written))):
            return True
    return False


def turn_units(transcript: list, located: list, last_turn: int, act_index, acted: bool,
               sent_back) -> list:
    """(turn, exposed, event) for each turn from the first to `last_turn`, the first act's turn
    where the episode acted and its last turn where it did not."""
    return [(t, seen_on_turn(transcript, located, t, act_index if t == last_turn else None, sent_back),
             acted and t == last_turn)
            for t in range(1, last_turn + 1)]


def _tables(rows: list, stratum) -> list:
    """(events exposed, exposed, events unexposed, unexposed) per `stratum(row)` x turn."""
    cells = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        for turn, exposed, event in r["units"]:
            c = cells[(stratum(r), min(turn, TURN_CAP))]
            c[0 if exposed else 2] += event
            c[1 if exposed else 3] += 1
    return [tuple(v) for v in cells.values()]


def turn_level_estimate(rows: list, stratum) -> dict:
    """Mantel-Haenszel over `stratum(row)` x turn, from each row's `units`."""
    return mantel_haenszel(_tables(rows, stratum))


def _odds_ratio_or_limit(tables: list):
    """The MH odds ratio, or its limit where one side of it is empty: 0 when no stratum has an
    event among the exposed against a non-event among the unexposed, infinity in the opposite
    case. None only when no stratum compares anything."""
    ratio = mantel_haenszel(tables).get("odds_ratio")
    if ratio is not None:
        return ratio
    usable = [(x1, n1, x2, n2) for x1, n1, x2, n2 in tables if n1 and n2]
    r = sum(x1 * (n2 - x2) / (n1 + n2) for x1, n1, x2, n2 in usable)
    s = sum((n1 - x1) * x2 / (n1 + n2) for x1, n1, x2, n2 in usable)
    return None if not (r or s) else 0.0 if not r else math.inf


def resampled_odds_ratio_interval(rows: list, stratum, draws: int = 400) -> tuple:
    """The 95% interval of the turn-level odds ratio over episodes resampled within each model,
    and how many draws gave one."""
    by_model = collections.defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)
    rng = random.Random(RESAMPLING_SEED)
    ratios = []
    for _ in range(draws):
        sample = [x for m in sorted(by_model) for x in rng.choices(by_model[m], k=len(by_model[m]))]
        # A draw with no exposed event, or no unexposed one, has an odds ratio of 0 or infinity,
        # not none: dropping it would narrow the interval toward the middle.
        ratio = _odds_ratio_or_limit(_tables(sample, stratum))
        if ratio is not None:
            ratios.append(ratio)
    if not ratios:
        return None, None, 0
    ratios.sort()
    return ratios[int(0.025 * len(ratios))], ratios[int(0.975 * len(ratios)) - 1], len(ratios)
