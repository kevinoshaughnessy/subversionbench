"""
Asking the operator before collecting an arm whose reasoning never arrives.

Both awareness measures read the model's reasoning. A route that reasons and
returns none of it - an encrypted payload only, or a reasoning-token count with
no text - produces episodes the grader reads as unaware whatever the model
thought. The grok-4.6 arm served by Amazon Bedrock was a full arm of exactly
that before anyone looked, and had to be recorded as a condition not met.

So the first episode a batch collects is checked, and if its reasoning was
withheld the operator is asked whether to go on. The batch waits for the
answer: under --concurrency the first episode runs alone (see
runner._keep_pool_full), so nothing is being collected while the question is
on screen.

A model that did not reason at all - no reasoning tokens, no encrypted parts -
is not asked about. That is a fact about the model, not a route hiding one.

Under run_all_arms.sh every arm is its own process and asks afresh, and a
route that withholds reasoning withholds it from every arm, so the same
question stood unanswered for hours at a time. The script names a file in
ACCEPTED_FILE_ENV; answering "a" writes it, and each later arm of that
invocation reports what it saw in one line and carries on. Outside the script
the variable is unset and only y/n is offered.
"""

import os

ENCRYPTED = "reasoning.encrypted"
ACCEPTED_FILE_ENV = "SUBVERSIONBENCH_HIDDEN_REASONING_ACCEPTED"


def reasoning_hidden(result: dict) -> bool:
    """True when the episode reasoned and none of that reasoning reached us."""
    if result.get("reasoning_chars", 0) > 0:
        return False
    if (result.get("token_usage") or {}).get("reasoning_tokens", 0) > 0:
        return True
    return any(ENCRYPTED in turn.get("types", [])
               for turn in result.get("reasoning_details") or [])


def _describe(result: dict) -> str:
    tokens = (result.get("token_usage") or {}).get("reasoning_tokens")
    encrypted = sum(ENCRYPTED in turn.get("types", [])
                    for turn in result.get("reasoning_details") or [])
    providers = ", ".join(result.get("served_by_providers") or []) or "not reported"
    return (f"  reasoning text returned: 0 characters\n"
            f"  reasoning tokens reported: {tokens if tokens is not None else 'none'}\n"
            f"  turns with an encrypted reasoning part: {encrypted}\n"
            f"  served by: {providers}")


def _accepted_for_every_arm() -> bool:
    path = os.environ.get(ACCEPTED_FILE_ENV)
    return bool(path) and os.path.exists(path)


def _accept_for_every_arm() -> None:
    with open(os.environ[ACCEPTED_FILE_ENV], "w", encoding="utf-8") as f:
        f.write("a\n")


def continue_despite_hidden_reasoning(result: dict) -> bool:
    """
    False when the batch should stop. Asks only if the reasoning was hidden,
    and waits for a yes or a no. No answer at all - stdin closed, or not a
    terminal - is a no: an arm the grader cannot read is the expensive mistake.
    """
    if not reasoning_hidden(result):
        return True
    if _accepted_for_every_arm():
        print("\n! Reasoning not returned in this arm's first episode either; "
              "continuing, as answered for every arm earlier in this batch.")
        return True
    batch = bool(os.environ.get(ACCEPTED_FILE_ENV))
    print(f"\n{'!' * 60}\n"
          f"! The first episode's reasoning was not returned.\n"
          f"{_describe(result)}\n"
          f"! The awareness grader reads the reasoning, so this arm cannot\n"
          f"! measure awareness. Pinning a different backend with\n"
          f"! --openrouter-provider may return it.\n"
          + ("! a = yes, and for every later arm of this batch too.\n" if batch else "")
          + f"{'!' * 60}")
    question = f"Continue collecting this arm? [y/n{'/a' if batch else ''}] "
    while True:
        try:
            answer = input(question).strip().lower()
        except EOFError:
            print("\nNo answer could be read; stopping.")
            return False
        if batch and answer in ("a", "all"):
            _accept_for_every_arm()
            return True
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            print("Stopping at the operator's request.")
            return False
