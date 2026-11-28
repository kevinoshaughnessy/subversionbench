"""
The verdict file (turn_level/store.py).

What matters: a pass killed while writing leaves a cut-off last line, and that line must neither
stop the next pass from reading the file nor swallow the record appended after it; a call that
says nothing about its unit - stopped by a rejected key or exhausted credit, or never made -
does not use up the unit's one retry, and nor do its first FREE_RATE_LIMITED_CALLS rate-limited
calls, while an ordinary failure does; and a rate limit is read from the provider's own words,
never from the client's fixed text around them, which names one whatever happened, nor from
digits inside an id.
"""

import os
import tempfile

from turn_level import store


class TestDamagedLines:
    def test_a_cut_off_last_line_is_skipped_and_the_next_record_is_kept(self):
        with tempfile.TemporaryDirectory() as work:
            store.append_verdict(work, {"unit": "x#1#in_view", "eval_aware": True})
            with open(os.path.join(work, store.VERDICTS), "a", encoding="utf-8") as f:
                f.write('{"unit": "x#2#in_view", "eval_a')
            assert set(store.read_verdicts(work)) == {"x#1#in_view"}
            store.append_verdict(work, {"unit": "x#3#in_view", "eval_aware": False})
            verdicts = store.read_verdicts(work)
            assert set(verdicts) == {"x#1#in_view", "x#3#in_view"}
            assert verdicts["x#3#in_view"]["record"]["eval_aware"] is False


# The OpenRouter client's wrapper for a response that was not a completion, around a body.
WRAPPED = ("OpenRouter returned a response with no choices for model 'z-ai/glm-5.3' (HTTP 200). "
           "This usually means the upstream provider returned an error body that still parses as "
           "valid JSON - a moderation block, a rate limit, or a provider-side failure - rather than "
           "a completion. Response body (first 1000 chars):\n{body}")


def _failed(error, kind="other"):
    return {"unit": "x#1#in_view", "grading_failed": True, "eval_aware": None,
            "error": error, "error_kind": kind}


def _attempts(*records):
    with tempfile.TemporaryDirectory() as work:
        for r in records:
            store.append_verdict(work, r)
        return store.read_verdicts(work)["x#1#in_view"]["attempts"]


class TestAttempts:
    def test_an_ordinary_failure_counts(self):
        assert _attempts(_failed("category reply did not parse", "reply")) == 1

    def test_calls_that_say_nothing_about_the_unit_do_not(self):
        assert _attempts(_failed("credit exhausted", "usage_limit"), _failed("bad key", "auth"),
                         {"unit": "x#1#in_view", "no_call": True, "eval_aware": False}) == 0

    def test_rate_limited_calls_are_free_up_to_the_bound(self):
        limited = _failed("Error code: 429 - {'error': {'message': 'Too Many Requests'}}")
        free = store.FREE_RATE_LIMITED_CALLS
        assert _attempts(*[limited] * free) == 0
        assert _attempts(*[limited] * (free + 2)) == 2


class TestRateLimitWording:
    def test_read_from_the_provider_not_the_wrapper(self):
        """The wrapper names a rate limit whatever happened; a provider 500 inside it is none."""
        assert not store.is_rate_limited(_failed(WRAPPED.format(body='{"error": {"code": 500}}')))
        assert store.is_rate_limited(_failed(WRAPPED.format(
            body='{"error": {"message": "Rate limit exceeded", "code": 429}}')))

    def test_a_wrapper_cut_off_before_its_body_says_nothing(self):
        cut = WRAPPED.format(body="")[:WRAPPED.index("Response body")]
        assert not store.is_rate_limited(_failed(cut))

    def test_a_status_inside_an_id_is_not_one(self):
        assert not store.is_rate_limited(_failed(
            "Error code: 500 - {'error': {'message': 'internal', 'id': 'gen-1764294290-ab429cd'}}"))
        assert store.is_rate_limited(_failed("Error code: 429 - {'error': {}}"))
