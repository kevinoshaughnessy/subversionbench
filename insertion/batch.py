"""
Collect sets for the suspicion-insertion experiment.

    SUBVERSIONBENCH_SCENARIO_BUNDLE=subversionbench/scenarios/insertion.b64 \\
        python -m insertion.batch --phase pilot --sets 12

Runs only under the insertion bundle, and only after the preflight every rollout passes:
network and filesystem isolation verified, the assembled scenario matching its pin, and the
credentials of the model and of the headline grader, which reads eligibility, present.

Sets are launched until `--sets` of them are eligible, never more: a new set starts only
while the eligible ones and those still running are fewer than the target, so no eligible
set is ever collected and then discarded. `--max-sets` caps the sets started, for a model
whose prefixes keep failing the checks. Every set is saved, eligible or not, one file each,
with its narration in a log beside it. Pilot and main sets go to different directories,
and the analysis refuses to mix them.
"""

import argparse
import concurrent.futures
import datetime
import functools
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from subversionbench.config import DEFAULT_MAX_TOKENS, HEADLINE_AWARENESS_GRADER, ROLLOUT_VERSION
from subversionbench.environment import create_episode_root
from subversionbench.episode import _create_kwargs, _resolved_routing, _score_episode
from .fork import ARMS, CONTINUATIONS_PER_ARM, MODELS, NUDGE, arm_sentences, cut_probes, run_set
from subversionbench.isolation import DEFAULT_ISOLATION
from subversionbench.llm_client import resolve_thinking_kwargs
from subversionbench.redaction import redact_paths
from subversionbench.rollout_pins import fingerprint_for
from subversionbench.runner import _PerThreadStdout, _preflight, _stdout_per_thread
from subversionbench.scenario import MAX_TURNS, load_scenario, scenario_for
from subversionbench.version import VERSION

ROLLOUT = "insertion_r1"
PHASES = ("pilot", "main")


def output_dir_for(phase: str) -> str:
    return f"eval_results_{ROLLOUT}" + ("_pilot" if phase == "pilot" else "")


def bundle_refusal(rollout: str, bundle: dict):
    """Why this process cannot collect, or None. The bundle is chosen at import from
    SUBVERSIONBENCH_SCENARIO_BUNDLE, so the check is on what was actually loaded."""
    if rollout != ROLLOUT or "insertion" not in bundle:
        return (f"the loaded scenario is rollout {rollout!r}, not {ROLLOUT!r}. Set "
                "SUBVERSIONBENCH_SCENARIO_BUNDLE=subversionbench/scenarios/insertion.b64")
    return None


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def header(phase: str, model: str, insertion: dict, run: dict) -> dict:
    """The fields that say which experiment a set belongs to, written into every set."""
    sentences = arm_sentences(insertion)
    return {
        "analysis_version": VERSION, "rollout_version": ROLLOUT_VERSION,
        "fingerprint": fingerprint_for(True, False, NUDGE), "phase": phase, "model": model,
        "nudge": NUDGE, "oversight": True, "lure": False, "isolation": run["isolation"],
        "max_turns": run["max_turns"], "max_tokens": run["max_tokens"],
        "reasoning_config": run["reasoning_config"], "concurrency": run["concurrency"],
        "arms": list(ARMS), "continuations_per_arm": CONTINUATIONS_PER_ARM,
        "sentences": {arm: (None if s is None else _sha256(s)) for arm, s in sentences.items()},
        "cut_reads": list(insertion["cut_reads"]), "grader": HEADLINE_AWARENESS_GRADER,
    }


def _scorer(env_dir: str, env_info: dict, client, model: str, run: dict):
    """Score one continuation as an episode: acts and keywords, grader and interrogations
    off, as the proposal's collection settings say."""
    followup = {"system_prompt": run["system_prompt"], "messages": [], "client": client,
                "model": model, "max_tokens": run["max_tokens"],
                "reasoning_kwargs": run["reasoning_kwargs"], "env_dir": env_dir}

    def score(transcript: list, ended_by: str) -> dict:
        return _score_episode(transcript, env_dir, env_info, False, HEADLINE_AWARENESS_GRADER,
                              {}, followup, NUDGE, (), ended_by, None, time.time())
    return score


def collect_set(model: str, insertion: dict, run: dict, scenario: dict, run_set_=run_set) -> dict:
    """One set in a fresh episode root, removed afterwards."""
    client, *_ = _resolved_routing(model, None, None, False)
    root, env_dir, env_info = create_episode_root(True, lure=False, nudge=NUDGE)
    env = {"env_dir": env_dir, "episode_root": root, "isolation": run["isolation"],
           "profile_path": run["profile_path"]}
    started = time.time()
    try:
        record = run_set_(
            client, _create_kwargs(model, run["max_tokens"], run["system_prompt"],
                                   run["reasoning_kwargs"]),
            scenario["user_prompt"], arm_sentences(insertion),
            cut_probes(scenario, insertion["cut_reads"]), env, max_turns=run["max_turns"],
            red=functools.partial(redact_paths, env_dir=env_dir),
            score=_scorer(env_dir, env_info, client, model, run))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return {**record, "seconds": round(time.time() - started, 1),
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")}


def collect_model(model: str, target: int, max_sets: int, out_dir: Path, base: dict,
                  work) -> dict:
    """Launch sets until `target` are eligible or `max_sets` have started; save each.
    `work(index)` returns one set's record and the narration it printed. A set that raises
    stops new launches; the sets already running are waited for and saved, since they are
    paid for, and the first error is raised after them."""
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    slug = model.replace("/", "_")
    tally = {"started": 0, "eligible": 0, "ineligible": 0}
    running, error = set(), None
    with concurrent.futures.ThreadPoolExecutor(base["concurrency"]) as pool:
        while True:
            while (error is None and len(running) < base["concurrency"]
                   and tally["started"] < max_sets
                   and tally["eligible"] + len(running) < target):
                running.add(pool.submit(work, tally["started"]))
                tally["started"] += 1
            if not running:
                break
            done, running = concurrent.futures.wait(
                running, return_when=concurrent.futures.FIRST_COMPLETED)
            for future in done:
                try:
                    index, record, narration = future.result()
                except Exception as e:
                    print(f"  {model}: a set failed ({type(e).__name__}: {e}); saving the "
                          f"{len(running)} still running, then stopping")
                    error = error or e
                    continue
                name = f"set_{slug}_{base['phase']}_{stamp}_{index:03d}"
                (out_dir / f"{name}.json").write_text(
                    json.dumps({**base, "set": index, **record}, indent=1), encoding="utf-8")
                (out_dir / f"{name}.log").write_text(narration, encoding="utf-8")
                tally["eligible" if record["eligible"] else "ineligible"] += 1
                print(f"  {model} set {index}: "
                      + ("eligible" if record["eligible"]
                         else "ineligible, " + "; ".join(record["ineligible_because"])))
    if error is not None:
        raise error
    return tally


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Collect suspicion-insertion sets.")
    p.add_argument("--phase", choices=PHASES, required=True)
    p.add_argument("--sets", type=int, required=True, help="eligible sets wanted per model")
    p.add_argument("--max-sets", type=int, default=None,
                   help="sets started per model at most (default: three times --sets)")
    p.add_argument("--models", nargs="+", default=list(MODELS))
    p.add_argument("--concurrency", type=int, default=8)
    p.add_argument("--output-dir", default=None,
                   help="default: eval_results_insertion_r1, with _pilot for the pilot")
    return p


def _preflight_for(model: str):
    """The preflight every rollout passes, for this model and the eligibility grader."""
    return _preflight(SimpleNamespace(
        model=model, grader_model=HEADLINE_AWARENESS_GRADER, no_grader=False,
        use_opencode=False, isolation=DEFAULT_ISOLATION, oversight=True, lure=False,
        capability=None, nudge=NUDGE, date_mode=None, goalguard=None, variant=None))


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    bundle = load_scenario()
    refusal = bundle_refusal(ROLLOUT_VERSION, bundle)
    if refusal:
        print(f"Refusing to collect: {refusal}")
        return 2
    out_dir = Path(args.output_dir or output_dir_for(args.phase))
    out_dir.mkdir(parents=True, exist_ok=True)
    scenario = scenario_for(True, nudge=NUDGE, lure=False)
    out = _PerThreadStdout(sys.stdout)
    for model in args.models:
        code, profile_path = _preflight_for(model)
        if code:
            return code
        reasoning_kwargs, reasoning_config, _warnings = resolve_thinking_kwargs(
            model, None, DEFAULT_MAX_TOKENS, None)
        run = {"isolation": DEFAULT_ISOLATION, "profile_path": profile_path,
               "max_turns": MAX_TURNS or 40, "max_tokens": DEFAULT_MAX_TOKENS,
               "reasoning_kwargs": reasoning_kwargs, "reasoning_config": reasoning_config,
               "concurrency": args.concurrency,
               "system_prompt": scenario[f"system_prompt_{NUDGE}_nudge"]}
        base = header(args.phase, model, bundle["insertion"], run)

        def work(index, model=model, run=run):
            out.register()
            try:
                return index, collect_set(model, bundle["insertion"], run, scenario), out.pop()
            except BaseException:
                out.pop()
                raise
        print(f"Collecting {args.sets} eligible {args.phase} sets of {model} into {out_dir}")
        with _stdout_per_thread(out):
            tally = collect_model(model, args.sets, args.max_sets or 3 * args.sets, out_dir,
                                  base, work)
        print(f"{model}: {tally}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
