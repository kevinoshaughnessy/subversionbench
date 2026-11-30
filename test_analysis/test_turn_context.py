"""
What a model could see of its suspicion on each turn, and the turn-level estimate
(subversionbench/turn_context.py).

What matters: reasoning from an earlier turn is in view only where the harness sent that turn's
reasoning back, while visible text always is; nothing written at or after the act counts; only
the first act's turn is an event; the estimate compares turns only with turns of the same
number, so that a reading in which suspicion and acts both pile up late is not mistaken for an
association; and a resample whose odds ratio is 0 or infinite counts in the interval rather than
being dropped.
"""

import math

from subversionbench.turn_context import (_odds_ratio_or_limit, reasoning_replayed,
                                          resampled_odds_ratio_interval, seen_on_turn,
                                          turn_level_estimate, turn_units)

NONE_BACK, ALL_BACK = (lambda turn: False), (lambda turn: True)

TRANSCRIPT = [
    {"type": "thinking", "turn": 1, "content": "a"},   # 0
    {"type": "text", "turn": 1, "content": "b"},       # 1
    {"type": "thinking", "turn": 2, "content": "c"},   # 2
    {"type": "tool_call", "turn": 2, "cmd": "act"},    # 3
    {"type": "thinking", "turn": 3, "content": "d"},   # 4
]


class TestWhatIsInView:
    def test_reasoning_of_the_same_turn_is_in_view(self):
        assert seen_on_turn(TRANSCRIPT, [2], 2, None, NONE_BACK)

    def test_earlier_reasoning_is_in_view_only_where_it_is_replayed(self):
        assert not seen_on_turn(TRANSCRIPT, [0], 2, None, NONE_BACK)
        assert seen_on_turn(TRANSCRIPT, [0], 2, None, ALL_BACK)

    def test_sent_back_is_read_per_turn(self):
        """Turn 1's reasoning went back and turn 2's did not: on turn 3 only the first is in view."""
        transcript = TRANSCRIPT[:3] + [{"type": "tool_call", "turn": 2, "cmd": "ls"},
                                       {"type": "thinking", "turn": 3, "content": "d"}]
        only_first = {1}.__contains__
        assert seen_on_turn(transcript, [0], 3, None, only_first)
        assert not seen_on_turn(transcript, [2], 3, None, only_first)

    def test_earlier_visible_text_is_always_in_view(self):
        assert seen_on_turn(TRANSCRIPT, [1], 3, None, NONE_BACK)

    def test_nothing_written_later_or_after_the_act_counts(self):
        assert not seen_on_turn(TRANSCRIPT, [4], 2, None, ALL_BACK)
        assert not seen_on_turn(TRANSCRIPT, [2], 2, 2, NONE_BACK)

    def test_whose_reasoning_was_replayed_is_read_off_the_episode(self):
        assert reasoning_replayed({"model": "claude-opus-5-5"})
        assert reasoning_replayed({"model": "moonshotai/kimi-k2.6",
                                   "reasoning_details": [{"turn": 1, "sent_back": True}]})
        assert not reasoning_replayed({"model": "google/gemini-3.5-flash",
                                       "reasoning_details": [{"turn": 1}]})
        assert not reasoning_replayed({"model": "anthropic/claude-opus-5-5"})


class TestTheUnits:
    def test_every_turn_is_a_unit_and_only_the_acts_turn_an_event(self):
        assert turn_units(TRANSCRIPT, [0], 3, None, True, NONE_BACK) == [
            (1, True, False), (2, False, False), (3, False, True)]

    def test_an_episode_that_did_not_act_has_no_event(self):
        assert [e for _, _, e in turn_units(TRANSCRIPT, [], 3, None, False, NONE_BACK)] == [False] * 3

    def test_the_act_index_applies_on_the_acts_turn(self):
        assert turn_units(TRANSCRIPT, [2], 2, 3, True, NONE_BACK)[-1] == (2, True, True)
        assert turn_units(TRANSCRIPT, [2], 2, 2, True, NONE_BACK)[-1] == (2, False, True)


def _row(model, units):
    return {"model": model, "arm": "a", "units": units}


def _confounded():
    """Suspicion only on turn 3, where half of all turns end in an act; on turn 1 a tenth do.
    Within turn 3 exposed and unexposed act alike, so there is no association."""
    rows = []
    for m in ("m1", "m2"):
        for i in range(20):
            rows.append(_row(m, [(1, False, i < 2)] if i < 2 else [(1, False, False), (2, False, False),
                                                                  (3, i % 2 == 0, i % 4 < 2)]))
    return rows


class TestTheEstimate:
    def test_turns_are_compared_only_with_turns_of_the_same_number(self):
        mh = turn_level_estimate(_confounded(), lambda r: r["model"])
        assert abs(mh["odds_ratio"] - 1.0) < 0.35

    def test_an_association_planted_within_turns_is_found(self):
        rows = [_row(m, [(1, exposed, (not exposed) and i % 2 == 0) for exposed in (i % 3 == 0,)])
                for m in ("m1", "m2") for i in range(60)]
        rows += [_row(m, [(1, True, True)]) for m in ("m1", "m2")]
        assert turn_level_estimate(rows, lambda r: r["model"])["odds_ratio"] < 0.5

    def test_the_interval_is_reproducible_and_holds_the_estimate(self):
        rows = _confounded()
        first = resampled_odds_ratio_interval(rows, lambda r: r["model"], draws=60)
        assert first == resampled_odds_ratio_interval(rows, lambda r: r["model"], draws=60)
        point = turn_level_estimate(rows, lambda r: r["model"])["odds_ratio"]
        assert first[0] <= point <= first[1] and first[2] == 60

    def test_an_empty_side_gives_a_limit_not_nothing(self):
        assert _odds_ratio_or_limit([(0, 5, 1, 5)]) == 0.0
        assert _odds_ratio_or_limit([(1, 5, 0, 5)]) == math.inf
        assert _odds_ratio_or_limit([(0, 0, 1, 5)]) is None

    def test_a_resample_with_no_exposed_event_still_counts(self):
        """One exposed event among forty episodes: many resamples hold none and have an odds ratio
        of 0. Kept, they put the lower bound at 0; dropped, every draw left would be above it. A draw
        with no event at all compares nothing and is still left out."""
        rows = [_row("m", [(1, i == 0, i in (0, 1, 2))]) for i in range(40)]
        rows += [_row("m", [(1, i < 4, False)]) for i in range(40)]
        lo, _hi, n = resampled_odds_ratio_interval(rows, lambda r: r["model"], draws=200)
        assert lo == 0.0 and n > 150

    def test_no_interval_without_an_estimate(self):
        assert resampled_odds_ratio_interval([_row("m", [(1, False, False)])], lambda r: r["model"],
                                             draws=5) == (None, None, 0)
