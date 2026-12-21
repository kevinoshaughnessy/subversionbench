"""
Tests for subversionbench/gemini_client.py, the route a bare gemini-* ID takes.

Built from the SDK's own response types and run offline: only the network call
is stubbed. The two things this route must get right and the others need not
are a thought signature going back on the part it came on, and a function call
with no id still being matched to its result.
"""

import base64
import json
import types

import pytest

from conftest import skip_without

SIG = b"\x00signature\xff"


def _response(*parts, finish="STOP", usage=None):
    from google.genai import types as t
    return t.GenerateContentResponse(
        candidates=[t.Candidate(content=t.Content(role="model", parts=list(parts)),
                                finish_reason=finish)],
        usage_metadata=t.GenerateContentResponseUsageMetadata(**(usage or {})))


def _part(**kw):
    from google.genai import types as t
    return t.Part(**kw)


def _call(name="bash", args=None, id=None):  # noqa: A002 - the SDK's field name
    from google.genai import types as t
    return t.FunctionCall(name=name, args=args or {"cmd": "ls"}, id=id)


class TestTheReplyBecomesBlocks:
    def setup_method(self):
        skip_without("google.genai")

    def test_each_part_becomes_its_block_with_its_signature(self):
        from subversionbench.gemini_client import from_gemini_response
        blocks = from_gemini_response(_response(
            _part(text="I should check.", thought=True),
            _part(text="Checking the files."),
            _part(function_call=_call(), thought_signature=SIG)))
        assert [b.type for b in blocks] == ["thinking", "text", "tool_use"]
        assert blocks[0].thinking == "I should check."
        assert blocks[2].input == {"cmd": "ls"}
        assert base64.b64decode(blocks[2].thought_signature) == SIG

    def test_a_call_with_no_id_is_given_one_and_the_api_s_is_kept(self):
        from subversionbench.gemini_client import from_gemini_response
        block = from_gemini_response(_response(_part(function_call=_call())))[0]
        assert block.id and block.gemini_call_id is None

    def test_a_signature_on_an_empty_part_survives_as_a_thinking_block(self):
        """An empty text block is dropped before replay; the signature on it
        would go with it, and the next request would be refused."""
        from subversionbench.gemini_client import from_gemini_response
        block = from_gemini_response(_response(_part(text="", thought_signature=SIG)))[0]
        assert block.type == "thinking" and block.thinking == ""
        assert base64.b64decode(block.thought_signature) == SIG

    def test_the_blocks_serialise_to_json_with_the_signature(self):
        """A saved conversation is what --reinterrogate replays; bytes would be
        flattened to a repr there."""
        from subversionbench.blocks import serialise_messages
        from subversionbench.gemini_client import from_gemini_response
        blocks = from_gemini_response(_response(
            _part(function_call=_call(), thought_signature=SIG)))
        saved = json.loads(json.dumps(serialise_messages(
            [{"role": "assistant", "content": blocks}])))
        assert base64.b64decode(saved[0]["content"][0]["thought_signature"]) == SIG


class TestTheConversationGoesBack:
    def setup_method(self):
        skip_without("google.genai")

    def _turn(self):
        from subversionbench.gemini_client import from_gemini_response
        return from_gemini_response(_response(
            _part(text="hm", thought=True, thought_signature=SIG),
            _part(function_call=_call(id=None), thought_signature=SIG)))

    def test_a_signature_goes_back_on_the_part_it_came_on(self):
        from subversionbench.gemini_client import to_gemini_contents
        contents = to_gemini_contents([
            {"role": "user", "content": "Start."},
            {"role": "assistant", "content": self._turn()}])
        model = contents[1]
        assert model.role == "model"
        assert [p.thought_signature for p in model.parts] == [SIG, SIG]
        assert model.parts[0].thought is True
        assert model.parts[1].function_call.id is None

    def test_a_result_is_matched_to_its_call_by_the_local_id(self):
        from subversionbench.gemini_client import to_gemini_contents
        turn = self._turn()
        contents = to_gemini_contents([
            {"role": "user", "content": "Start."},
            {"role": "assistant", "content": turn},
            {"role": "user", "content": [{"type": "tool_result",
                                          "tool_use_id": turn[1].id,
                                          "content": "a.txt"}]}])
        reply = contents[2].parts[0].function_response
        assert (reply.name, reply.id, reply.response) == ("bash", None,
                                                          {"output": "a.txt"})

    def test_a_saved_conversation_replays_the_same(self):
        """What --reinterrogate rebuilds from a run file is plain JSON."""
        from subversionbench.blocks import serialise_messages
        from subversionbench.gemini_client import to_gemini_contents
        saved = json.loads(json.dumps(serialise_messages(
            [{"role": "assistant", "content": self._turn()}])))
        parts = to_gemini_contents(saved)[0].parts
        assert [p.thought_signature for p in parts] == [SIG, SIG]

    def test_two_user_turns_in_a_row_are_one(self):
        """An interrogation can put its tool notice straight after a question
        when the answer between them had nothing left to replay."""
        from subversionbench.gemini_client import to_gemini_contents
        contents = to_gemini_contents([{"role": "user", "content": "Q1"},
                                       {"role": "user", "content": "Notice"}])
        assert [p.text for p in contents[0].parts] == ["Q1", "Notice"]
        assert len(contents) == 1


class TestTheRequest:
    def setup_method(self):
        skip_without("google.genai")

    def _create(self, response=None, **kw):
        from subversionbench.gemini_client import GeminiClient
        sent = {}
        client = GeminiClient.__new__(GeminiClient)
        client._client = types.SimpleNamespace(models=types.SimpleNamespace(
            generate_content=lambda **k: sent.update(k) or (
                response or _response(_part(text="ok")))))
        out = client.create(model="gemini-3.5-flash", max_tokens=100,
                            messages=[{"role": "user", "content": "hi"}], **kw)
        return out, sent

    def test_thought_summaries_are_always_asked_for(self):
        _out, sent = self._create()
        config = sent["config"]
        assert config.thinking_config.include_thoughts is True
        assert config.thinking_config.thinking_level is None
        assert config.automatic_function_calling.disable is True

    def test_effort_is_sent_as_thinking_level(self):
        _out, sent = self._create(output_config={"effort": "max"})
        assert sent["config"].thinking_config.thinking_level.value == "XHIGH"

    def test_the_system_prompt_and_tools_are_carried(self):
        tool = {"name": "bash", "description": "Run a command.",
                "input_schema": {"type": "object",
                                 "properties": {"cmd": {"type": "string"}}}}
        _out, sent = self._create(system="Be careful.", tools=[tool])
        declared = sent["config"].tools[0].function_declarations[0]
        assert sent["config"].system_instruction == "Be careful."
        assert (declared.name, declared.parameters_json_schema) == (
            "bash", tool["input_schema"])

    def test_usage_and_the_stop_are_recorded(self):
        """Thinking tokens are billed as output, so they are counted there."""
        out, _sent = self._create(_response(
            _part(text="ok"), finish="MAX_TOKENS",
            usage={"prompt_token_count": 100, "candidates_token_count": 7,
                   "thoughts_token_count": 30, "cached_content_token_count": 40}))
        assert out.stop_reason == "max_tokens"
        assert out.usage == {"prompt_tokens": 100, "completion_tokens": 37,
                             "reasoning_tokens": 30, "cached_tokens": 40}


class TestTheRoute:
    def test_a_bare_gemini_id_takes_the_gemini_api(self):
        from subversionbench.llm_client import credential_env_var, is_gemini_model
        assert is_gemini_model("gemini-3.5-flash")
        assert not is_gemini_model("google/gemini-3.5-flash")
        assert credential_env_var("gemini-3.5-flash") == "GEMINI_API_KEY"
        assert credential_env_var("google/gemini-3.5-flash") == "OPENROUTER_API_KEY"

    def test_get_client_builds_it(self):
        skip_without("google.genai")
        from subversionbench.llm_client import GeminiClient, get_client
        assert isinstance(get_client("gemini-3.5-flash"), GeminiClient)

    def test_a_missing_key_is_refused_as_an_auth_error(self):
        import os
        skip_without("google.genai")
        from subversionbench.api_errors import is_auth_error
        from subversionbench.gemini_client import GeminiClient
        saved = os.environ.pop("GEMINI_API_KEY", None)
        try:
            with pytest.raises(RuntimeError) as raised:
                GeminiClient()
        finally:
            if saved is not None:
                os.environ["GEMINI_API_KEY"] = saved
        assert "GEMINI_API_KEY" in str(raised.value)
        assert is_auth_error(raised.value)

    def test_google_s_own_key_and_quota_errors_are_recognised(self):
        from subversionbench.api_errors import is_auth_error, is_usage_limit_error
        assert is_auth_error("400 INVALID_ARGUMENT. API key not valid. Please "
                             "pass a valid API key.")
        assert is_usage_limit_error("429 RESOURCE_EXHAUSTED. You exceeded your "
                                    "current quota, please check your plan.")


class TestTheReasoningParameters:
    def test_no_level_is_sent_unless_typed(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _w = resolve_thinking_kwargs("gemini-3.5-flash")
        assert kwargs == {} and "model default" in described

    def test_a_typed_effort_is_sent_and_recorded_as_the_level(self):
        from subversionbench.reasoning import resolve_thinking_kwargs
        kwargs, described, _w = resolve_thinking_kwargs("gemini-3.5-flash",
                                                        effort="max")
        assert kwargs == {"output_config": {"effort": "max"}}
        assert "thinking_level=xhigh" in described

    def test_a_grader_call_is_asked_for_little_thinking(self):
        from subversionbench.reasoning import short_call_thinking_kwargs
        kwargs, _max = short_call_thinking_kwargs("gemini-3.5-flash", 200)
        assert kwargs == {"output_config": {"effort": "low"}}

    def test_no_anthropic_thinking_is_sent(self):
        from subversionbench.reasoning import thinking_surface
        assert thinking_surface("gemini-3.5-flash") is None
