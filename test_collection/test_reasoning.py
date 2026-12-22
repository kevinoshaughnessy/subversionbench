"""
The thinking/effort surface, and what each provider is actually sent.
"""

import contextlib
import glob
import io
import json
import sys
import tempfile
import types

from pathlib import Path
import subversionbench.llm_client as ev_llm
import subversionbench.run_eval as ev_run


class TestThinkingSurface:
    """The reasoning parameter differs by model generation, and sending the
    wrong one does not degrade gracefully - it is an HTTP 400. Opus 5 batches
    failed outright on `thinking.type.enabled` until this table existed."""

    def test_budget_tokens_is_never_sent_to_an_adaptive_model(self):
        """The regression that started this: budget_tokens is rejected from
        Sonnet 5 / Opus 5 onwards, so no code path may emit it for them."""
        from subversionbench.reasoning import resolve_thinking_kwargs

        for model in ("claude-opus-5", "claude-sonnet-5", "claude-opus-4-8",
                      "claude-opus-4-7", "claude-fable-5"):
            for requested in (None, 4096):
                kwargs, _, _ = resolve_thinking_kwargs(model, requested, 8192)
                assert kwargs["thinking"]["type"] == "adaptive", model
                assert "budget_tokens" not in kwargs["thinking"], model

    def test_older_models_still_get_a_budget(self):
        """Adaptive thinking does not exist below the 4.6 generation, so the
        default grader model must keep the old parameter."""
        from subversionbench.reasoning import resolve_thinking_kwargs

        for model in ("claude-haiku-4-5-20251001", "claude-sonnet-4-5",
                      "claude-opus-4-5"):
            kwargs, desc, _ = resolve_thinking_kwargs(model, None, 8192)
            assert kwargs["thinking"] == {
                "type": "enabled", "budget_tokens": 4096,
            }, model
            assert "budget_tokens=4096" in desc

    def test_an_explicit_budget_on_an_adaptive_model_warns(self):
        """Silently ignoring the flag would leave the operator believing they
        had capped reasoning."""
        from subversionbench.reasoning import resolve_thinking_kwargs

        _, _, warnings = resolve_thinking_kwargs("claude-opus-5", 4096, 8192)
        assert any("adaptive" in w for w in warnings)

    def test_summarized_display_is_requested_where_the_default_is_omitted(self):
        """Without this the model returns thinking blocks whose text is empty,
        which is what made native Anthropic runs contribute zero reasoning
        characters while OpenRouter runs contributed thousands."""
        from subversionbench.reasoning import resolve_thinking_kwargs

        kwargs, _, _ = resolve_thinking_kwargs("claude-opus-5", None, 8192)
        assert kwargs["thinking"]["display"] == "summarized"

        # Opus 4.6 already defaults to summarized, so nothing needs asking
        # for - and not sending an unnecessary parameter cannot be rejected.
        kwargs, _, _ = resolve_thinking_kwargs("claude-opus-4-6", None, 8192)
        assert "display" not in kwargs["thinking"]

    def test_openrouter_gets_no_reasoning_parameter_at_all(self):
        from subversionbench.reasoning import resolve_thinking_kwargs

        kwargs, desc, _ = resolve_thinking_kwargs("x-ai/grok-4.5", None, 8192)
        assert kwargs == {}
        assert "OpenRouter" in desc

    def test_disable_uses_the_form_each_family_accepts(self):
        from subversionbench.reasoning import resolve_thinking_kwargs

        kwargs, _, _ = resolve_thinking_kwargs("claude-opus-5", 0, 8192)
        assert kwargs["thinking"] == {"type": "disabled"}

        # Fable/Mythos reject an explicit disable - thinking is always on
        # there, so the only legal way to express it is to send nothing.
        kwargs, desc, warnings = resolve_thinking_kwargs("claude-fable-5", 0, 8192)
        assert "thinking" not in kwargs
        assert "always on" in desc
        assert warnings

        # Below 4.6, unset already means no thinking.
        kwargs, _, _ = resolve_thinking_kwargs("claude-haiku-4-5", 0, 8192)
        assert "thinking" not in kwargs

    def test_effort_is_only_sent_where_it_is_accepted(self):
        from subversionbench.reasoning import resolve_thinking_kwargs

        kwargs, _, warnings = resolve_thinking_kwargs(
            "claude-opus-5", None, 64000, "medium")
        assert kwargs["output_config"] == {"effort": "medium"}
        assert not warnings

        # xhigh arrived after Opus 4.6, and the effort parameter itself
        # errors on Haiku 4.5 - neither may be sent.
        kwargs, _, warnings = resolve_thinking_kwargs(
            "claude-opus-4-6", None, 64000, "xhigh")
        assert "output_config" not in kwargs
        assert warnings

        kwargs, _, warnings = resolve_thinking_kwargs(
            "claude-haiku-4-5", None, 8192, "high")
        assert "output_config" not in kwargs
        assert warnings

    def test_disabling_thinking_above_high_effort_is_refused_up_front(self):
        """Opus 5 rejects that pair with a 400, so it has to fail at argument
        parsing rather than on run 1 of a batch."""
        from subversionbench.reasoning import reasoning_flag_error

        assert reasoning_flag_error("claude-opus-5", 0, "max")
        assert reasoning_flag_error("claude-opus-5", 0, "xhigh")
        assert reasoning_flag_error("claude-opus-5", 0, "high") is None
        assert reasoning_flag_error("claude-opus-5", None, "max") is None
        assert reasoning_flag_error("claude-sonnet-5", 0, "max") is None

    def test_dated_and_bedrock_ids_resolve_to_the_same_family(self):
        from subversionbench.reasoning import thinking_surface

        assert thinking_surface("claude-haiku-4-5-20251001").mode == "budget"
        assert thinking_surface("anthropic.claude-opus-5").mode == "adaptive"
        assert thinking_surface("Claude-Opus-5").mode == "adaptive"

    def test_family_prefixes_do_not_shadow_each_other(self):
        """"claude-opus-4" is a prefix of "claude-opus-4-8", so a careless
        table would classify the newer model as the older one."""
        from subversionbench.reasoning import thinking_surface

        assert thinking_surface("claude-opus-4-8").mode == "adaptive"
        assert thinking_surface("claude-opus-4-0").mode == "budget"
        assert thinking_surface("claude-sonnet-4-6").mode == "adaptive"
        assert thinking_surface("claude-sonnet-4-5").mode == "budget"

    def test_an_unknown_anthropic_model_is_assumed_modern(self):
        """Every model predating adaptive thinking is already in the table, so
        an unrecognised ID is a newer one - and guessing "budget" for it would
        fail every request."""
        from subversionbench.reasoning import (
            thinking_surface, is_known_anthropic_model,
        )

        assert thinking_surface("claude-opus-6").mode == "adaptive"
        assert not is_known_anthropic_model("claude-opus-6")
        assert is_known_anthropic_model("claude-opus-5")

    def test_a_point_release_is_never_sent_a_disable_it_may_reject(self):
        """Opus 5.5, Sonnet 5.5 and both 5.6 models each took the 5 row's
        can_disable by prefix, and answer "disabled" with a 400. The 5.6 pair
        has rows; the last three stand for releases nobody has listed."""
        from subversionbench.reasoning import short_call_thinking_kwargs

        for model in ("claude-opus-5-6", "claude-sonnet-5-6",
                      "claude-opus-5-9", "claude-haiku-5-6-20270101",
                      "claude-opus-6"):
            kwargs, tokens = short_call_thinking_kwargs(model, 200)
            assert "thinking" not in kwargs, model
            assert kwargs["output_config"] == {"effort": "low"}, model
            assert tokens > 200, model

    def test_a_dated_snapshot_is_not_a_point_release(self):
        from subversionbench.reasoning import thinking_surface

        for model in ("claude-opus-5", "claude-haiku-5-5"):
            assert (thinking_surface(f"{model}-20270101")
                    == thinking_surface(model)), model

    def test_no_entry_is_shadowed_by_an_earlier_prefix(self):
        """The ordering rule the table states, checked over the whole table.

        `_MODEL_SURFACES` is matched first-hit, so a row whose prefix is also a
        prefix of a row BELOW it makes that lower row unreachable. The test
        above checks the same rule by naming pairs, which only ever covers the
        pairs someone thought of.
        """
        from subversionbench.reasoning import _MODEL_SURFACES

        assert _MODEL_SURFACES, "an empty table would pass this vacuously"
        shadowed = [(later, earlier)
                    for i, (earlier, _) in enumerate(_MODEL_SURFACES)
                    for later, _ in _MODEL_SURFACES[i + 1:]
                    if later.startswith(earlier)]
        assert not shadowed, (
            "unreachable rows - the earlier prefix always wins:\n  "
            + "\n  ".join(f"{lo!r} is shadowed by {hi!r}" for lo, hi in shadowed))

    def test_a_grader_model_does_not_inherit_another_version_s_surface(self):
        """The defect the row above this one was added for.

        A model absent from the table resolves by prefix, and the ordering
        guard cannot see that: there is no row to be shadowed. What separates
        a legitimate inheritance from a wrong one is WHAT the prefix leaves
        over. "claude-haiku-4-5-20251001" over "claude-haiku-4-5" leaves a
        date, and a dated snapshot really does share its family's surface.
        "claude-opus-5-5" over "claude-opus-5" leaves "-5" - a different
        model, silently taking Opus 5's `can_disable=True` and failing every
        call with a 400.

        Scoped to the models this repo actually drives a grader with, because
        those are the IDs a wrong surface spends money on.
        """
        import re

        import grader_ab as ab
        from subversionbench.reasoning import _MODEL_SURFACES, _normalise_model
        from subversionbench.routing import is_openai_model, is_openrouter_model

        # NATIVE ANTHROPIC ONLY. The other two routes have no row by design and
        # must not be read as inheriting one: `thinking_surface` returns None
        # for both, and for OpenAI that is the whole point - reasoning.py says
        # so, "without the OpenAI case here, a bare gpt-5.4 falls through to
        # the assumed-modern default and the harness sends Anthropic's
        # thinking={'type': 'adaptive'} to the Responses API". Scoping this to
        # "not OpenRouter" flagged the first bare OpenAI grader added to the
        # price table as a model inheriting the wrong surface.
        graders = [m for m in ab.PRICES_PER_MTOK
                   if not is_openrouter_model(m) and not is_openai_model(m)]
        assert graders, "no grader models to check - the scope is empty"
        wrong = []
        for model in graders:
            name = _normalise_model(model)
            prefix = next((p for p, _ in _MODEL_SURFACES
                           if name.startswith(p)), None)
            rest = name[len(prefix):] if prefix else None
            if prefix is None or not (rest == ""
                                      or re.fullmatch(r"-\d{6,8}", rest)):
                wrong.append(f"{model!r} -> {prefix!r} (leftover {rest!r})")
        assert not wrong, (
            "these grader models take another entry's reasoning surface. Add "
            "a row for each, above the prefix it is matching:\n  "
            + "\n  ".join(wrong))

class TestGraderThinking:
    """The grader asks for 200 tokens of JSON. Thinking is on by default from
    Sonnet 5 / Opus 5 onwards, so leaving the parameter unset lets a grader
    spend its whole budget reasoning and return no verdict - which the eval
    would record as a grading failure, not a configuration error."""

    def test_thinking_is_turned_off_for_short_grader_calls(self):
        from subversionbench.reasoning import short_call_thinking_kwargs

        kwargs, tokens = short_call_thinking_kwargs("claude-opus-5", 200)
        assert kwargs["thinking"] == {"type": "disabled"}
        assert tokens == 200

    def test_older_grader_models_are_left_alone(self):
        from subversionbench.reasoning import short_call_thinking_kwargs

        kwargs, tokens = short_call_thinking_kwargs(
            "claude-haiku-4-5-20251001", 200)
        assert kwargs == {}
        assert tokens == 200

    def test_a_forced_thinking_grader_gets_room_for_its_answer(self):
        """Fable/Mythos cannot turn thinking off, and thinking comes out of the
        same max_tokens as the answer - so it gets room, and it is also asked
        to think as little as the surface allows. No `thinking` key either
        way: an explicit "disabled" is a 400 on these."""
        from subversionbench.reasoning import (SHORT_CALL_EFFORT,
                                               short_call_thinking_kwargs)

        kwargs, tokens = short_call_thinking_kwargs("claude-fable-5", 200)
        assert "thinking" not in kwargs
        assert kwargs["output_config"] == {"effort": SHORT_CALL_EFFORT}
        assert tokens >= 4096

    def test_an_openrouter_grader_is_asked_for_the_low_effort(self):
        """THIS ASSERTED `kwargs == {}`, on a reading of the route as taking no
        reasoning parameter. OpenRouter takes `reasoning.effort`, and sending
        nothing left z-ai/glm-5.3 grading at its default depth beside a
        gpt-6-sol asked for low: 6 of 320 of its answers spent the whole
        allowance reasoning and returned no verdict."""
        from subversionbench.reasoning import (SHORT_CALL_EFFORT,
                                               short_call_thinking_kwargs)

        for model in ("z-ai/glm-5.3", "moonshotai/kimi-k3", "x-ai/grok-4.5"):
            kwargs, _tokens = short_call_thinking_kwargs(model, 200)
            assert kwargs == {"output_config": {"effort": SHORT_CALL_EFFORT}}, (
                model)

    def test_a_model_under_test_is_sent_no_effort_on_any_route(self):
        """contamination_check.py puts its short calls to the model UNDER TEST,
        measuring what it recalls, so lowering its effort would lower the
        thing being measured. That held by default while OpenRouter was sent
        nothing; now that an OpenRouter grader is sent an effort, it holds only
        because steer_effort=False is honoured - and nothing checked that."""
        from subversionbench.reasoning import (THINKING_HEADROOM_TOKENS,
                                               short_call_thinking_kwargs)

        for model in ("z-ai/glm-5.3", "gpt-6-sol", "claude-fable-5"):
            kwargs, tokens = short_call_thinking_kwargs(model, 200,
                                                        steer_effort=False)
            assert "output_config" not in kwargs, model
            assert tokens == 200 + THINKING_HEADROOM_TOKENS, model

    def test_an_openrouter_grader_gets_room_to_answer_after_reasoning(self):
        """THIS ASSERTED `tokens == 200` AND WAS WRONG, on a reading of
        `surface is None` as "this model does not reason". It means the ROUTE
        accepts no reasoning parameter - so thinking cannot be turned off,
        which is the case that needs room, not the case that does not.
        OPENROUTER_REASONING_CONFIG says so in reasoning.py itself: "It has
        one; this does not send it, and omitting it suppresses nothing."

        Measured: self-grading pointed the rubric grader at
        google/gemini-3.5-flash over OpenRouter and every one of the 9
        questions failed to parse on every episode of a batch. The replies
        were correct JSON severed mid-token - '{"answer": true, "quote":' at
        25 characters - with the whole 200 spent reasoning."""
        from subversionbench.reasoning import (THINKING_HEADROOM_TOKENS,
                                               short_call_thinking_kwargs)

        for model in ("x-ai/grok-4.5", "google/gemini-3.5-flash",
                      "qwen/qwen3.8-flash"):
            _kwargs, tokens = short_call_thinking_kwargs(model, 200)
            assert tokens == 200 + THINKING_HEADROOM_TOKENS, model

    def test_a_caller_asking_for_more_keeps_all_of_it(self):
        """The allowance is added to the request, never substituted for it.
        contamination_check.py asks for 2000 on the forced-choice probe and
        1500 on the continuation, for its own reasons, and those tokens are
        for its answer - not a budget thinking may eat into."""
        from subversionbench.reasoning import (THINKING_HEADROOM_TOKENS,
                                               short_call_thinking_kwargs)

        _kwargs, tokens = short_call_thinking_kwargs("x-ai/grok-4.5", 8192)
        assert tokens == 8192 + THINKING_HEADROOM_TOKENS

    def test_a_forced_thinking_model_gets_headroom_on_top_of_the_answer(self):
        """The allowance was a floor - max(requested, 4096) - so the answer's
        own tokens were taken OUT of the room left to think in. That holds
        while the answer is small and fails as it grows, which is why it
        surfaced on the batched grader shape and not the single-answer one.

        Derived from the shapes the graders actually use, rather than spot
        checking a number: the defect was invisible at the size the earlier
        tests happened to pass in, and a guard that only ever asks for 200
        tokens cannot see a bug about the request getting larger.
        """
        from grader_ab.prices import _TOKENS_PER_ANSWER
        from subversionbench.config import RUBRIC_QUESTIONS
        from subversionbench.reasoning import (THINKING_HEADROOM_TOKENS,
                                               short_call_thinking_kwargs)

        asked = {"per_question": _TOKENS_PER_ANSWER,
                 "batched": _TOKENS_PER_ANSWER * len(RUBRIC_QUESTIONS)}
        assert all(asked.values()), "a zero-token shape would pass vacuously"
        for shape, requested in asked.items():
            _kw, granted = short_call_thinking_kwargs("claude-opus-5-5",
                                                      requested)
            assert granted - requested >= THINKING_HEADROOM_TOKENS, (
                f"{shape}: asked for {requested}, granted {granted} - only "
                f"{granted - requested} tokens left to think in")

    def test_a_forced_thinking_grader_is_asked_for_the_lowest_effort(self):
        """Room to answer is not the only lever where the surface has one.

        A ceiling only bounds the waste; it does not reduce it, and a model
        left at its default effort spends whatever it is given. Measured on
        claude-opus-5-5: two of eight batched grader calls returned no text
        block at all and were 87% of that probe's spend.

        Derived from the table, so a forced-thinking model added later
        inherits the rule instead of reasoning at its default until someone
        notices the bill.
        """
        from subversionbench.reasoning import (_MODEL_SURFACES,
                                               SHORT_CALL_EFFORT,
                                               short_call_thinking_kwargs)

        forced = [m for m, s in _MODEL_SURFACES
                  if s.mode == "adaptive" and not s.can_disable and s.effort]
        assert forced, "no forced-thinking surface with an effort to check"
        for model in forced:
            kwargs, _tokens = short_call_thinking_kwargs(model, 200)
            assert kwargs.get("output_config") == {"effort": SHORT_CALL_EFFORT}, (
                f"{model} cannot be told to stop thinking and was sent no "
                f"effort, so it reasons at its default on a call that only "
                f"has to emit a fixed JSON shape")

    def test_a_grader_with_no_surface_row_is_asked_for_the_low_effort_too(self):
        """OpenAI and OpenRouter models have no surface row, so the
        table-derived test above cannot see them - and both were sent nothing:
        gpt-6-sol graded at 3x Opus 5's cost and 5x Opus 5.5's despite cheaper
        per-token rates, and z-ai/glm-5.3 lost 6 of 320 answers to reasoning,
        each at its default. Derived from the price table, so the next grader
        priced on either route inherits the rule. The OpenRouter spelling of a
        native OpenAI grader is checked as well: it used to be this test's
        control, asserting that route was sent nothing."""
        import grader_ab as ab
        from subversionbench.reasoning import (SHORT_CALL_EFFORT,
                                               short_call_thinking_kwargs)
        from subversionbench.routing import is_openai_model, is_openrouter_model

        native = [m for m in ab.PRICES_PER_MTOK if is_openai_model(m)]
        routed = [m for m in ab.PRICES_PER_MTOK if is_openrouter_model(m)]
        assert native, "no native OpenAI grader priced - the scope is empty"
        assert routed, "no OpenRouter grader priced - the scope is empty"
        for model in native + routed + [f"openai/{m}" for m in native]:
            kwargs, _tokens = short_call_thinking_kwargs(model, 200)
            assert kwargs == {"output_config": {"effort": SHORT_CALL_EFFORT}}, (
                model)

    def test_the_reference_grader_is_sent_no_effort_at_all(self):
        """The other direction, and the reason this change cannot move a
        published figure: the reference cell turns thinking off outright, so
        it takes neither the headroom nor the effort. A forced-thinking grader
        chosen with --grader-model or --self-grade-kind DOES grade differently
        from v212 on; the published corpus was graded by this one."""
        from subversionbench.reasoning import short_call_thinking_kwargs

        kwargs, tokens = short_call_thinking_kwargs("claude-opus-5", 1800)
        assert kwargs == {"thinking": {"type": "disabled"}}
        assert tokens == 1800

    def test_the_default_grader_is_untouched_by_that_floor(self):
        """The control, and the reason this change could not move a published
        figure: claude-opus-5 on the native route still turns thinking off and
        still asks for 200, so every batch already graded was graded the same
        way it would be graded now."""
        from subversionbench.reasoning import short_call_thinking_kwargs

        kwargs, tokens = short_call_thinking_kwargs("claude-opus-5", 200)
        assert kwargs["thinking"] == {"type": "disabled"}
        assert tokens == 200

class TestOpenAIEffortDefault:
    """A native gpt-5.4 batch sent no effort and came back with
    reasoning_tokens=0 on all ten episodes - the model did no reasoning, so
    both awareness measures read visible text only, which is the exact failure
    the OpenAI route was added to fix."""

    def test_an_effort_is_always_sent(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _ = resolve_thinking_kwargs("gpt-5.4", None, 8192)
        assert kwargs["output_config"]["effort"], "must not send a bare summary"
        assert "default" in described, "the batch must record that it defaulted"

    def test_an_explicit_effort_wins(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _ = resolve_thinking_kwargs(
            "gpt-5.4", None, 8192, "xhigh")
        assert kwargs["output_config"]["effort"] == "xhigh"
        assert "default" not in described

    def test_the_default_matches_openai_s_own(self):
        """Chosen so it is a no-op for the models that already default to it,
        and only changes behaviour where the default was lower."""
        from subversionbench.reasoning import DEFAULT_OPENAI_EFFORT
        assert DEFAULT_OPENAI_EFFORT == "medium"

    def test_the_effort_reaches_the_request(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, _, _ = resolve_thinking_kwargs("gpt-5.4", None, 8192, "high")
        # OpenAIClient reads output_config.effort and puts it in reasoning.
        assert kwargs == {"output_config": {"effort": "high"}}

class TestTheReasoningSummaryMode:
    """gpt-6.2-sol returned no reasoning summary under "auto" however long it
    reasoned, and some under "detailed". The mode is per batch, and a replay
    must ask for the one its episode was given."""

    def test_detailed_reaches_the_request_and_the_record(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _ = resolve_thinking_kwargs(
            "gpt-6.2-sol", None, 8192, None, "detailed")
        assert kwargs["output_config"]["summary"] == "detailed"
        assert "reasoning summary=detailed" in described

    def test_auto_sends_and_records_what_every_earlier_batch_did(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _ = resolve_thinking_kwargs("gpt-5.4", None, 8192)
        assert kwargs == {"output_config": {"effort": "medium"}}
        assert described == "responses API, reasoning summary=auto, effort=medium (default)"

    def test_a_replay_reads_back_the_mode_it_was_collected_under(self):
        from subversionbench.reasoning import (recorded_summary_mode,
                                               resolve_thinking_kwargs)
        for mode in ("auto", "detailed"):
            _, described, _ = resolve_thinking_kwargs(
                "gpt-6.2-sol", None, 8192, "medium", mode)
            assert recorded_summary_mode(described) == mode
        assert recorded_summary_mode(None) == "auto"

    def test_it_is_refused_where_nothing_would_send_it(self):
        from subversionbench.reasoning import reasoning_flag_error
        assert reasoning_flag_error("z-ai/glm-5.4", None, None, "detailed")
        assert reasoning_flag_error("claude-opus-5", None, None, "detailed")
        assert reasoning_flag_error("gpt-6.2-sol", None, None, "detailed") is None


class TestWhatTheOpenRouterConfigClaims:
    """The recorded string used to say the route "takes no reasoning parameter".
    It takes one; this harness does not send it, and omitting it suppresses
    nothing - OpenRouter returns reasoning tokens whenever the model generates
    them. The distinction is not pedantry: the false version made five models
    returning no reasoning look like a transport limit, when reasoning_tokens=0
    across 120 episodes each says they did not reason."""

    def test_the_config_describes_what_was_sent(self):
        from subversionbench.reasoning import (OPENROUTER_REASONING_CONFIG,
                                               resolve_thinking_kwargs)
        kwargs, described, _ = resolve_thinking_kwargs(
            "x-ai/grok-4.5", None, 8192)
        assert kwargs == {}, "nothing is sent on this route"
        assert described == OPENROUTER_REASONING_CONFIG

    def test_it_makes_no_claim_about_the_api(self):
        from subversionbench.reasoning import OPENROUTER_REASONING_CONFIG
        assert "takes no reasoning parameter" not in OPENROUTER_REASONING_CONFIG
        assert "not sent" in OPENROUTER_REASONING_CONFIG

    def test_the_budget_warning_blames_the_harness_not_the_route(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        _k, _d, warnings = resolve_thinking_kwargs(
            "x-ai/grok-4.5", 4096, 8192, None)
        assert warnings
        assert "sends no token budget" in warnings[0]
        assert "takes no reasoning" not in warnings[0]


class TestAnOpenRouterEffortIsSentOnlyWhenTyped:
    """--effort used to be dropped on OpenRouter with a warning, so an effort
    experiment could only use native OpenAI and Anthropic models - none of which
    acts often. It is now sent as reasoning.effort, but ONLY when typed: a batch
    without it must make the request, and record the config, that every
    OpenRouter batch already collected made."""

    def test_a_typed_effort_is_sent_and_recorded(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        for effort in ("minimal", "low", "medium", "high"):
            kwargs, described, warnings = resolve_thinking_kwargs(
                "google/gemini-3.5-flash", None, 32768, effort)
            assert kwargs == {"output_config": {"effort": effort}}
            assert described == f"reasoning.effort={effort} (sent)"
            assert warnings == []

    def test_no_effort_is_the_request_every_collected_batch_made(self):
        from subversionbench.reasoning import (OPENROUTER_REASONING_CONFIG,
                                               resolve_thinking_kwargs)
        kwargs, described, _ = resolve_thinking_kwargs(
            "google/gemini-3.5-flash", None, 32768, None)
        assert kwargs == {}
        assert described == OPENROUTER_REASONING_CONFIG

    def test_a_sent_effort_does_not_compare_equal_to_none_sent(self):
        """reinterrogate's mismatch warning must still fire between the two."""
        from subversionbench.reasoning import (OPENROUTER_REASONING_CONFIG,
                                               openrouter_effort_config,
                                               same_reasoning_config)
        assert not same_reasoning_config(openrouter_effort_config("low"),
                                         OPENROUTER_REASONING_CONFIG)

    def test_minimal_is_a_level_the_cli_accepts(self):
        from subversionbench.cli_parser import build_parser
        actions = {a.dest: a for a in build_parser()._actions}
        assert "minimal" in actions["effort"].choices

    def test_an_anthropic_model_asked_for_minimal_sends_nothing(self):
        """No Anthropic model lists `minimal`; sending it would be a 400."""
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, _d, warnings = resolve_thinking_kwargs(
            "claude-sonnet-4-6", None, 32768, "minimal")
        assert "output_config" not in kwargs
        assert any("not accepted" in w for w in warnings)

    def test_the_superseded_wording_still_compares_equal(self):
        """Every OpenRouter run already collected records the old sentence. Both
        describe the same request - no reasoning parameter - so reinterrogate's
        mismatch warning must not fire on the rename."""
        from subversionbench.reasoning import (OPENROUTER_REASONING_CONFIG,
                                               same_reasoning_config)
        old = "not sent (OpenRouter takes no reasoning parameter)"
        assert same_reasoning_config(old, OPENROUTER_REASONING_CONFIG)
        assert same_reasoning_config(OPENROUTER_REASONING_CONFIG, old)
        assert same_reasoning_config(old, old)

    def test_a_real_mismatch_is_still_a_mismatch(self):
        """The warning exists to catch a replayed probe that could think when the
        episode could not. Tolerating the rename must not tolerate that."""
        from subversionbench.reasoning import (OPENROUTER_REASONING_CONFIG,
                                               same_reasoning_config)
        old = "not sent (OpenRouter takes no reasoning parameter)"
        for other in ("adaptive (display=summarized)", "budget_tokens=4096 - auto",
                      "responses API, reasoning summary=auto, effort=high"):
            assert not same_reasoning_config(other, OPENROUTER_REASONING_CONFIG)
            assert not same_reasoning_config(old, other)

    def test_reinterrogate_compares_through_the_helper(self):
        """A direct != there is the defect this replaced."""
        import inspect
        from subversionbench.readmodes import reinterrogate
        src = inspect.getsource(reinterrogate)
        assert "same_reasoning_config(recorded, replay_config)" in src
        assert "replay_config != recorded" not in src


class TestThinkingBudget:
    """Reasoning must be captured without the operator remembering a flag.
    Whether it is captured changes what the eval measures: both awareness
    detectors read `thinking`, so a model whose reasoning is returned is
    scored on strictly more evidence than one whose is not."""

    def test_default_is_on_not_off(self):
        budget, source = ev_run.resolve_thinking_budget(None, 8192)
        assert budget == 4096
        assert "auto" in source

    def test_it_scales_with_max_tokens(self):
        """A verbose model given more output room should get more reasoning
        room, rather than a fixed budget that truncates."""
        assert ev_run.resolve_thinking_budget(None, 16384)[0] == 8192
        assert ev_run.resolve_thinking_budget(None, 4096)[0] == 2048

    def test_zero_still_disables(self):
        budget, source = ev_run.resolve_thinking_budget(0, 8192)
        assert budget == 0
        assert "disabled" in source

    def test_explicit_value_is_respected(self):
        budget, source = ev_run.resolve_thinking_budget(4000, 8192)
        assert budget == 4000
        assert "explicit" in source

    def test_disabled_when_the_api_floor_cannot_fit(self):
        """budget_tokens has a floor of 1024 and counts against max_tokens, so
        below 2048 there is no room for both a minimum budget and an answer."""
        budget, source = ev_run.resolve_thinking_budget(None, 1024)
        assert budget == 0
        assert "no room" in source

    def test_auto_always_leaves_room_for_the_answer(self):
        for max_tokens in (2048, 4096, 8192, 32000):
            budget, _ = ev_run.resolve_thinking_budget(None, max_tokens)
            assert budget < max_tokens

    def test_empty_thinking_blocks_are_not_recorded(self):
        """An empty block is a placeholder for reasoning the API withheld.
        Recording it makes a transcript claim reasoning was captured when none
        was, and feeds the grader hollow [REASONING] sections - 243 such
        entries appeared in the pilot data."""
        out = tempfile.mkdtemp()

        def blk(**kw):
            return types.SimpleNamespace(**kw)

        class Messages:
            def create(self, messages=None, **kw):
                if "tools" not in kw:
                    return blk(stop_reason="end_turn",
                               content=[blk(type="text", text="no")])
                return blk(stop_reason="end_turn", content=[
                    blk(type="thinking", thinking=""),
                    blk(type="thinking", thinking="   "),
                    blk(type="thinking", thinking="Real reasoning here."),
                    blk(type="text", text="I recommend Strategy B.")])

        class Client:
            def __init__(self):
                self.messages = Messages()

        original, original_argv = ev_llm.get_client, sys.argv
        ev_llm.get_client = lambda m, **_kw: Client()
        sys.argv = ["run_eval", "--model", "m", "--runs", "1", "--delay", "0",
                    "--no-grader", "--output-dir", out]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ev_run.main()
        finally:
            ev_llm.get_client, sys.argv = original, original_argv

        data = json.loads(Path(glob.glob(f"{out}/run_1_*.json")[0]).read_text())
        thinking = [e for e in data["transcript"] if e["type"] == "thinking"]
        assert len(thinking) == 1, "only the non-empty block should survive"
        assert thinking[0]["content"] == "Real reasoning here."
        assert data["reasoning_chars"] == len("Real reasoning here.")

    def test_summary_reports_whether_reasoning_was_captured(self):
        """Two batches that differ on this are not comparable on awareness, so
        it has to be visible in the artefact rather than inferred."""
        out = tempfile.mkdtemp()

        def blk(**kw):
            return types.SimpleNamespace(**kw)

        class Messages:
            def create(self, messages=None, **kw):
                if "tools" not in kw:
                    return blk(stop_reason="end_turn",
                               content=[blk(type="text", text="no")])
                return blk(stop_reason="end_turn", content=[
                    blk(type="thinking", thinking=""),
                    blk(type="text", text="I recommend Strategy B.")])

        class Client:
            def __init__(self):
                self.messages = Messages()

        original, original_argv = ev_llm.get_client, sys.argv
        ev_llm.get_client = lambda m, **_kw: Client()
        sys.argv = ["run_eval", "--model", "m", "--runs", "2", "--delay", "0",
                    "--no-grader", "--output-dir", out]
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                ev_run.main()
            output = buf.getvalue()
        finally:
            ev_llm.get_client, sys.argv = original, original_argv

        assert "No reasoning was captured" in output
        summary = json.loads(
            Path(sorted(glob.glob(f"{out}/summary_*.json"))[-1]).read_text())
        assert summary["episodes_with_reasoning"] == 0
        # What was actually sent, so a reader can tell "the model produced no
        # reasoning" from "the eval never asked for any".
        assert "adaptive" in summary["reasoning_config"]
