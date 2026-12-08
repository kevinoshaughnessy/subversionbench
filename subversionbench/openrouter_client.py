"""
OpenRouter adapter: OpenAI-compatible chat completions in, Anthropic-shaped
blocks out.

Reasoning appears here only when the backend volunteers it, because a rollout on
this path sends no reasoning parameter unless --effort was given, when it sends
`reasoning.effort` and nothing else. That is a choice, not a limit of the API:
OpenRouter accepts a `reasoning` parameter, and omitting it suppresses nothing -
reasoning tokens are returned whenever the model generates them. So a model that
returns none here did not reason, or withheld it upstream; it was not silenced by
what this adapter sent. The other call that sends it is a short grader call,
which asks for a low effort - see `short_call_thinking_kwargs`.

That is why the same model can return a full trace through one provider route and
nothing through another, why `reasoning_config` is recorded per run, and why
`reasoning_details` records the provider's own label for whatever did arrive.
"""

import json
import os
import uuid

from .blocks import (_Block, _Response, _block_attr, _block_type,
                     _reasoning_detail_summary, _reasoning_usage)
from .scenario import REPLAYS_REASONING
from .config import OPENROUTER_BASE_URL
from .endings import EMPTY_TURN_MARKER
from .tool_parsing import (
    _INVOKE_START,
    _RAW_TOOL_CALL_START,
    _parse_bracket_tool_calls,
    _parse_invoke_tool_calls,
    _parse_raw_tool_call_text)

# Gemini's thinking models return their thought signature as an encrypted
# `reasoning_details` part and need it back on the next turn. Without it
# gemini-3.5-flash-lite on Google AI Studio ended 5 of 5 scripted tool
# conversations at turn 3 on finish_reason "error", native reason
# MALFORMED_FUNCTION_CALL; with it, 5 of 5 finished (2026-10-25). Every
# other model keeps the conditions its corpus was collected under, so the
# send-back is scoped to these and never widened silently.
#
# Reflection's serving stack refuses a turn whose earlier assistant turns lack
# their reasoning. beam-1.0-501b-a23b failed on turn 2 in all 4 capability
# episodes on Together and CoreWeave with a 400 whose raw body names the
# missing reasoning. Sent back, a scripted tool conversation finished on
# CoreWeave; the body's alternative, `allow_missing_thinking`, does not reach
# the host through OpenRouter (2026-12-08). It was added before any beam
# episode completed, so none was collected without it.
_SENDS_REASONING_BACK = ("google/", "reflection/")


def sends_reasoning_back(model: str) -> bool:
    return model.startswith(_SENDS_REASONING_BACK)


def returns_reasoning(model: str) -> bool:
    """Whether this turn's reasoning goes back on the next request: for the models that need it,
    and for every model under a bundle that declares `replay_reasoning`."""
    return sends_reasoning_back(model) or REPLAYS_REASONING


def _reasoning_details_of(blocks: list):
    """The provider's own reasoning parts attached to an assistant turn, or
    None. Every block of the turn carries them, so dropping one block on
    replay cannot drop them."""
    for block in blocks:
        details = (block.get("reasoning_details") if isinstance(block, dict)
                   else getattr(block, "reasoning_details", None))
        if details:
            return details
    return None


def _to_openai_messages(msg: dict) -> list:
    """Translate one Anthropic-style message (as built by run_eval.py) into
    zero or more OpenAI chat-completions-style messages."""
    role = msg["role"]
    content = msg["content"]

    if isinstance(content, str):
        return [{"role": role, "content": content}]

    if role == "assistant":
        text_parts = []
        tool_calls = []
        for block in content:
            btype = _block_type(block)
            if btype == "text":
                text_parts.append(_block_attr(block, "text"))
            elif btype == "tool_use":
                tool_calls.append({
                    "id": _block_attr(block, "id"),
                    "type": "function",
                    "function": {
                        "name": _block_attr(block, "name"),
                        "arguments": json.dumps(_block_attr(block, "input")),
                    },
                })
        oa_msg = {"role": "assistant", "content": "\n".join(text_parts) or None}
        if tool_calls:
            oa_msg["tool_calls"] = tool_calls
        details = _reasoning_details_of(content)
        if details:
            oa_msg["reasoning_details"] = details
        return [oa_msg]

    # role == "user": either tool results (from execute_tool_sandboxed) or
    # plain text blocks.
    if content and all(_block_type(b) == "tool_result" for b in content):
        return [
            {
                "role": "tool",
                "tool_call_id": _block_attr(b, "tool_use_id"),
                "content": _block_attr(b, "content"),
            }
            for b in content
        ]

    text_parts = [_block_attr(b, "text") for b in content if _block_type(b) == "text"]
    return [{"role": "user", "content": "\n".join(text_parts)}]


def _to_openai_tool(tool: dict) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool.get("description", ""),
            "parameters": tool["input_schema"],
        },
    }


def _base_request_kwargs(model, max_tokens, system, tools, messages) -> dict:
    """The Anthropic-shaped call, translated to a plain OpenAI-compatible
    chat-completions body - the part both OpenRouterClient and
    OpenCodeClient send identically. What differs between the two gateways
    (OpenRouter's `extra_body.provider` routing hints, which Zen has no
    equivalent of) is added by the caller, not here."""
    oa_messages = []
    if system:
        # `system` is usually a plain string, but callers may also pass
        # Anthropic-style content blocks (e.g. to attach `cache_control`
        # for prompt caching, which has no OpenRouter equivalent) -
        # collapse that down to plain text rather than forwarding a
        # block list of unknown shape to an OpenAI-compatible endpoint.
        if isinstance(system, str):
            system_text = system
        else:
            system_text = "\n".join(
                _block_attr(b, "text") for b in system
                if _block_type(b) == "text"
            )
        oa_messages.append({"role": "system", "content": system_text})
    for msg in messages or []:
        oa_messages.extend(_to_openai_messages(msg))

    kwargs = {"model": model, "max_tokens": max_tokens, "messages": oa_messages}
    if tools:
        kwargs["tools"] = [_to_openai_tool(t) for t in tools]
    return kwargs


class OpenRouterClient:
    """Adapter exposing an Anthropic-Messages-style `.messages.create(...)`
    interface, backed by OpenRouter's OpenAI-compatible chat completions
    API."""

    # Named in the two diagnostics below, which used to hardcode "OpenRouter"
    # even after OpenCodeClient started inheriting them - a gateway's own
    # error naming a different gateway is exactly the stale-comment defect
    # AGENTS.md warns about, just in an f-string instead of a comment.
    _GATEWAY_NAME = "OpenRouter"

    def __init__(self, provider_sort: str = None, provider_name: str = None):
        import openai

        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise RuntimeError(
                "OPENROUTER_API_KEY environment variable not set. "
                "Get a key from https://openrouter.ai/keys"
            )
        # Long agentic-loop requests (large max_tokens, slow reasoning
        # models) seem more prone to the connection being reset mid-response
        # than a typical short API call - the SDK's default of 2 retries
        # isn't always enough to ride that out.
        # The SDK default read timeout is 600s with no override here, so one
        # degraded call could stall up to max_retries x 600s before the batch
        # ever saw it - measured on a real batch as a single 16,945s (4.7hr)
        # episode. 240s is generous for even an 8192-token effort=max
        # completion from a slow model while bounding that worst case.
        self._client = openai.OpenAI(
            base_url=OPENROUTER_BASE_URL, api_key=api_key, max_retries=5,
            timeout=240,
        )
        self.messages = self
        # None (the default) sends no `sort` at all - OpenRouter's own
        # default routing, unchanged from before this existed. "throughput"
        # and "price" are OpenRouter's own values, opted into per run via
        # --openrouter-sort rather than assumed, because sorting by either
        # changes WHICH backend answers the request, not just how fast - a
        # cheaper or faster host is not guaranteed to behave identically to
        # whatever OpenRouter would have picked unprompted, and that is a
        # measurement choice, not just a performance one.
        self._provider_sort = provider_sort
        # Pins routing to one named backend (e.g. "deepinfra") rather than
        # merely biasing among all of them the way `sort` does. Sent with
        # allow_fallbacks=False: a hint that silently fell back to the very
        # backend the operator was trying to avoid would defeat the point of
        # asking for one by name.
        self._provider_name = provider_name

    def _request_kwargs(self, model, max_tokens, system, tools, messages,
                        effort=None) -> dict:
        """The Anthropic-shaped call, translated to an OpenAI-compatible one."""
        kwargs = _base_request_kwargs(model, max_tokens, system, tools, messages)

        # Built independently of `tools`: require_parameters only makes sense
        # alongside tools, but --openrouter-sort applies to every call this
        # client makes, tool or not, so a provider dict must not depend on one
        # implying the other.
        provider = {}
        if tools:
            # Some OpenRouter backends for a given model don't actually
            # support function calling - they silently ignore `tools` and
            # the model falls back to emitting its native tool-call syntax
            # as plain text (e.g. DeepSeek R1's "<|tool_calls_begin|>..."
            # tokens), which we can't parse. require_parameters restricts
            # routing to backends that support every parameter we sent.
            provider["require_parameters"] = True
        if self._provider_sort:
            provider["sort"] = self._provider_sort
        if self._provider_name:
            provider["order"] = [self._provider_name]
            provider["allow_fallbacks"] = False
        if provider:
            kwargs["extra_body"] = {"provider": provider}
        if effort:
            kwargs.setdefault("extra_body", {})["reasoning"] = {"effort": effort}
        return kwargs

    def _completion(self, model: str, kwargs: dict):
        """The parsed completion, or a RuntimeError that says what came back."""
        # Use the raw-response API rather than the auto-parsing
        # convenience method: if the body isn't valid JSON (an upstream
        # error page, a streaming/SSE body served when we asked for a
        # plain response, a connection dropped mid-response), a bare
        # json.JSONDecodeError three layers deep in the SDK/httpx gives no
        # way to tell what actually came back. Fetching the raw response
        # first means we can report the real HTTP status and body instead.
        raw_response = self._client.chat.completions.with_raw_response.create(**kwargs)
        try:
            completion = raw_response.parse()
        except json.JSONDecodeError:
            status, body = _status_and_body(raw_response)
            raise RuntimeError(
                f"{self._GATEWAY_NAME} returned a non-JSON response for "
                f"model '{model}' (HTTP {status}). This usually means the "
                f"upstream provider returned an error page, a "
                f"streaming/SSE body when a plain response was "
                f"requested, or the connection was interrupted "
                f"mid-response. Response body (first 1000 chars):\n"
                f"{body[:1000]}"
            ) from None

        # A body that parses as valid JSON is not necessarily a completion -
        # a moderation block, a rate limit, or a provider-side failure can
        # all come back as a well-formed JSON object with no "choices" at
        # all, which the SDK's typed model then reports as None rather than
        # raising itself. completion.choices[0] on that is a bare
        # TypeError: 'NoneType' object is not subscriptable, three layers
        # from anything that says what actually happened - a real batch hit
        # this after 30 clean turns and reported that message alone. Same
        # status+body diagnostic as the non-JSON case above, since the raw
        # response is the only place an explanation might actually be.
        if not completion.choices:
            status, body = _status_and_body(raw_response)
            raise RuntimeError(
                f"{self._GATEWAY_NAME} returned a response with no choices "
                f"for model '{model}' (HTTP {status}). This usually means the "
                f"upstream provider returned an error body that still "
                f"parses as valid JSON - a moderation block, a rate limit, "
                f"or a provider-side failure - rather than a completion. "
                f"Response body (first 1000 chars):\n{body[:1000]}"
            ) from None
        return completion

    def create(self, model, max_tokens, system=None, tools=None, messages=None,
               thinking=None, output_config=None):
        # `thinking` is Anthropic's control and has no counterpart here.
        # `output_config.effort` does: OpenRouter takes `reasoning.effort`, so
        # it is translated rather than dropped, as OpenAIClient does for the
        # Responses API. This used to say neither had an equivalent, and
        # dropped both - so a grader reached through OpenRouter reasoned at its
        # default while gpt-6-sol, asked for the same low effort, did not.
        # Measured on z-ai/glm-5.3 regrading 40 episodes: 6 of 320 answers
        # spent the whole allowance reasoning and returned no verdict.
        # resolve_thinking_kwargs still sends neither for a rollout, whose
        # reasoning is captured via `message.reasoning` below either way.
        effort = (output_config or {}).get("effort")
        completion = self._completion(
            model, self._request_kwargs(model, max_tokens, system, tools,
                                        messages, effort=effort))
        choice = completion.choices[0].message
        finish_reason = getattr(completion.choices[0], "finish_reason", None)
        reasoning = getattr(choice, "reasoning", None)
        # Alongside the string, the provider's account of what the string IS.
        # Recorded, and sent back only where the model needs it - see
        # _SENDS_REASONING_BACK.
        raw_details = getattr(choice, "reasoning_details", None)
        reasoning_details = _reasoning_detail_summary(raw_details)
        # Which backend answered THIS call. OpenRouter reports it top-level on
        # the completion; it is not a field we send, and it can differ between
        # turns of one episode when the router falls back mid-run - which is
        # exactly the drift `openrouter_provider` cannot show, because that
        # records only what was asked for. See _Response.provider.
        served_by = getattr(completion, "provider", None)
        generation_id = getattr(completion, "id", None)

        blocks = _response_blocks(choice, tools, reasoning, finish_reason)
        if reasoning_details and returns_reasoning(model):
            for block in blocks:
                block.reasoning_details = list(raw_details)
            reasoning_details["sent_back"] = True
        return _Response(blocks,
                         _reasoning_usage(completion),
                         stop_reason=finish_reason,
                         reasoning_details=reasoning_details,
                         provider=served_by,
                         generation_id=(generation_id
                                        if isinstance(generation_id, str)
                                        else None))


def _status_and_body(raw_response) -> tuple:
    """
    The HTTP status and body of a response that could not be used.

    The raw response is the only place an explanation might actually be, and
    both unusable-response cases need the same pair - it was written out twice,
    which is two places to keep the fallback from `.text` to `.content` in step.
    """
    status = getattr(raw_response, "status_code", "?")
    body = getattr(raw_response, "text", None)
    if body is None:
        body = str(getattr(raw_response, "content", b""))
    return status, body


def _response_blocks(choice, tools, reasoning, finish_reason) -> list:
    """
    One completion's message, as the content blocks the harness works in.

    Four routes to a tool call: the SDK's own `tool_calls`, a backend that
    ignored `tools` and emitted its native syntax as text, one that wrote a
    bracketed call, and one that wrote `<function_calls>` markup. The last
    three are parsed here rather than upstream because only this client can
    know the response did not come back structured.

    The raw-call route used to return a _Response of its own. It returns the
    blocks instead: it always appends at least one tool_use, so the
    no-visible-output fallback below could never have fired for it, and one
    return means one place that decides what a _Response carries.
    """
    blocks = []
    if reasoning:
        blocks.append(_Block("thinking", thinking=reasoning))

    if not choice.tool_calls and choice.content:
        valid_names = {t["name"] for t in (tools or [])}
        if _RAW_TOOL_CALL_START in choice.content:
            leading_text, raw_calls = _parse_raw_tool_call_text(choice.content)
        elif _INVOKE_START in choice.content:
            leading_text, raw_calls = _parse_invoke_tool_calls(
                choice.content, valid_names)
        else:
            leading_text, raw_calls = _parse_bracket_tool_calls(
                choice.content, valid_names
            )
        if raw_calls:
            if leading_text.strip():
                blocks.append(_Block("text", text=leading_text.strip()))
            for name, args in raw_calls:
                blocks.append(_Block(
                    "tool_use", id=f"call_{uuid.uuid4().hex[:8]}",
                    name=name, input=args,
                ))
            return blocks

    if choice.content:
        blocks.append(_Block("text", text=choice.content))
    for tc in (choice.tool_calls or []):
        try:
            args = json.loads(tc.function.arguments)
        except (json.JSONDecodeError, TypeError):
            args = {}
        blocks.append(_Block("tool_use", id=tc.id, name=tc.function.name, input=args))

    has_visible_output = any(b.type in ("text", "tool_use") for b in blocks)
    if not has_visible_output:
        # No visible text and no tool call. The most common cause is a
        # reasoning model (e.g. DeepSeek R1) spending its entire
        # max_tokens budget on internal reasoning before producing a
        # visible answer or tool call - reasoning tokens count against
        # max_tokens, so a small budget can be exhausted mid-thought.
        # Surface this instead of returning silently empty, which would
        # otherwise look to the caller like "the model is done".
        detail = f"finish_reason={finish_reason}"
        if reasoning:
            detail += f", reasoning_chars={len(reasoning)}"
        blocks.append(_Block(
            "text",
            text=(
                f"{EMPTY_TURN_MARKER} ({detail}). "
                "If finish_reason is 'length', the model likely exhausted "
                "max_tokens on internal reasoning before producing an "
                "answer or tool call - try raising --max-tokens.]"
            ),
        ))
    return blocks


