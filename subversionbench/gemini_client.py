"""
Gemini adapter: Google's own Gemini API in, Anthropic-shaped blocks out.

Exists because OpenRouter bars this account from Google's models (2026-12-21),
so a bare `gemini-*` ID reaches the model through Google's API instead, the
way a bare `gpt-*` ID reaches OpenAI's. A `google/...` ID still names the
OpenRouter route, and the two are different rollout paths.

Two things this route has to carry that the others do not:

  THOUGHT SIGNATURES. Gemini returns an opaque signature on the parts of a
  turn that reasoned, and the next request must send each one back on the same
  part, or the API rejects a function call in the current turn. The signature
  arrives as bytes, which serialise_messages would flatten to a repr, so it is
  kept on the block as base64 text and decoded on the way back.

  CALL IDS. The API may return a function call with no id, and the harness
  matches a tool result to its call by id. A call without one is given a
  local id, and the API's own (None) is what goes back to it.

Reasoning comes back as thought SUMMARIES, asked for with include_thoughts:
the same regime as OpenAI's Responses route and Anthropic's summarised
thinking, not a full trace.
"""

import base64
import json
import os

from .blocks import _Block, _Response, _block_attr, _block_type

# --effort to Gemini's thinking_level. Gemini's top level is "xhigh", so "max"
# is sent as that; reasoning_config records the level actually sent.
THINKING_LEVELS = {"minimal": "minimal", "low": "low", "medium": "medium",
                   "high": "high", "xhigh": "xhigh", "max": "xhigh"}


def _signature_text(part) -> str | None:
    signature = getattr(part, "thought_signature", None)
    return base64.b64encode(signature).decode("ascii") if signature else None


def _signature_bytes(block) -> bytes | None:
    text = _attr(block, "thought_signature")
    return base64.b64decode(text) if text else None


def _attr(block, name, default=None):
    """`_block_attr` for a field only this route's blocks carry."""
    if isinstance(block, dict):
        return block.get(name, default)
    return getattr(block, name, default)


def _assistant_parts(content, calls: dict) -> list:
    """An assistant turn's blocks as Gemini parts, each with its signature."""
    from google.genai import types
    parts = []
    for block in content:
        btype, signature = _block_type(block), _signature_bytes(block)
        if btype == "thinking":
            parts.append(types.Part(text=_block_attr(block, "thinking"),
                                    thought=_attr(block, "gemini_thought", True),
                                    thought_signature=signature))
        elif btype == "text":
            parts.append(types.Part(text=_block_attr(block, "text"),
                                    thought_signature=signature))
        elif btype == "tool_use":
            name, api_id = _block_attr(block, "name"), _attr(block, "gemini_call_id")
            calls[_block_attr(block, "id")] = (name, api_id)
            parts.append(types.Part(
                function_call=types.FunctionCall(
                    id=api_id, name=name, args=_block_attr(block, "input") or {}),
                thought_signature=signature))
    return parts


def _user_parts(content, calls: dict) -> list:
    """A user turn's blocks as Gemini parts: text, or the result of a call."""
    from google.genai import types
    if isinstance(content, str):
        return [types.Part(text=content)]
    parts = []
    for block in content:
        btype = _block_type(block)
        if btype == "text":
            parts.append(types.Part(text=_block_attr(block, "text")))
        elif btype == "tool_result":
            result = _block_attr(block, "content")
            if not isinstance(result, str):
                result = json.dumps(result, default=str)
            name, api_id = calls.get(_block_attr(block, "tool_use_id"), ("bash", None))
            parts.append(types.Part(function_response=types.FunctionResponse(
                id=api_id, name=name, response={"output": result})))
    return parts


def to_gemini_contents(messages: list) -> list:
    """Anthropic-style messages to Gemini contents, consecutive turns of one
    role joined - an interrogation can put a notice straight after a question
    when the answer it follows had nothing left to replay."""
    from google.genai import types
    calls, contents = {}, []
    for msg in messages or []:
        role = "model" if msg["role"] == "assistant" else "user"
        parts = (_assistant_parts(msg["content"], calls) if role == "model"
                 else _user_parts(msg["content"], calls))
        if not parts:
            continue
        if contents and contents[-1].role == role:
            contents[-1].parts.extend(parts)
        else:
            contents.append(types.Content(role=role, parts=parts))
    return contents


def from_gemini_response(response) -> list:
    """The first candidate's parts as Anthropic-style blocks."""
    candidates = getattr(response, "candidates", None) or []
    content = getattr(candidates[0], "content", None) if candidates else None
    blocks = []
    for i, part in enumerate(getattr(content, "parts", None) or []):
        signature = _signature_text(part)
        call = getattr(part, "function_call", None)
        text = getattr(part, "text", None)
        if call is not None:
            blocks.append(_Block("tool_use", id=call.id or f"gemini_call_{i}",
                                 name=call.name, input=dict(call.args or {}),
                                 gemini_call_id=call.id,
                                 thought_signature=signature))
        elif getattr(part, "thought", None) or (signature and not text):
            # A signature can arrive on a part with no text. Kept as a thinking
            # block, which replayable_content passes back however empty, so the
            # signature reaches the next request; the transcript drops it.
            blocks.append(_Block("thinking", thinking=text or "",
                                 gemini_thought=bool(getattr(part, "thought", None)),
                                 thought_signature=signature))
        elif text is not None:
            blocks.append(_Block("text", text=text, thought_signature=signature))
    return blocks


def _usage(response) -> dict:
    """Gemini's counters under the names usage.token_counts reads. Thinking
    tokens are billed as output, so they are added to it as well as recorded."""
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return {}
    thoughts = getattr(meta, "thoughts_token_count", None) or 0
    out = {"prompt_tokens": getattr(meta, "prompt_token_count", None) or 0,
           "completion_tokens": (getattr(meta, "candidates_token_count", None)
                                 or 0) + thoughts,
           "reasoning_tokens": thoughts,
           "cached_tokens": getattr(meta, "cached_content_token_count", None) or 0}
    total = getattr(meta, "total_token_count", None)
    if total is not None:
        out["total_tokens"] = total
    return out


def _stop_reason(response):
    """The provider's own word for why it stopped, lower-cased: "stop",
    "max_tokens", "safety" and so on."""
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    reason = getattr(reason, "value", reason)
    return str(reason).lower() if reason else None


def _system_text(system):
    if system is None or isinstance(system, str):
        return system
    return "\n".join(_block_attr(b, "text") for b in system
                     if _block_type(b) == "text")


class GeminiClient:
    """Adapter exposing an Anthropic-Messages-style `.messages.create(...)`,
    backed by Google's Gemini API."""

    def __init__(self):
        from google import genai
        from google.genai import types

        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY environment variable not set. Get a key from "
                "https://aistudio.google.com/apikey.")
        # Bounded for the reason openai_client gives: the SDK's own default
        # lets one degraded call stall a batch for hours. Milliseconds here.
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
            timeout=240_000, retry_options=types.HttpRetryOptions(attempts=5)))
        self.messages = self

    def create(self, model, max_tokens, system=None, tools=None, messages=None,
               thinking=None, output_config=None):
        # `thinking` is Anthropic's control and has no counterpart here;
        # `output_config.effort` maps to thinking_level, as it maps to the
        # Responses API's effort on the OpenAI route.
        from google.genai import types
        effort = (output_config or {}).get("effort")
        config = types.GenerateContentConfig(
            max_output_tokens=max_tokens,
            system_instruction=_system_text(system) or None,
            thinking_config=types.ThinkingConfig(
                include_thoughts=True,
                thinking_level=THINKING_LEVELS.get(effort) if effort else None),
            # The harness runs each call itself; the SDK must not.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True))
        if tools:
            config.tools = [types.Tool(function_declarations=[
                types.FunctionDeclaration(
                    name=t["name"], description=t.get("description", ""),
                    parameters_json_schema=t.get("input_schema", {}))
                for t in tools])]
        response = self._client.models.generate_content(
            model=model, contents=to_gemini_contents(messages), config=config)
        return _Response(from_gemini_response(response), _usage(response),
                         stop_reason=_stop_reason(response))
