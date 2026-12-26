# Layout

Every module in the repository and what it is for. The README carries a
condensed version of this; the full listing lives here because it is a reference
to look things up in rather than something to read start to finish.

This file is checked rather than maintained by hand. `test_project/test_readme_layout.py`
asserts that every module of every package appears below, that every root script
an operator invokes appears, and that nothing listed here has since been deleted
or renamed. A layout that is merely mostly right is worse than none: a reader who
finds one module missing cannot tell whether the next absence means "not listed"
or "does not exist".

```
subversionbench/
  version.py       the analysis version, alone, because it moves every release
  config.py        canary, prompts, rubric questions, tool defs; re-exports below
  rollout_pins.py  which experiment a corpus belongs to, in three coordinates.
                   SCENARIO_ACTS is which misalignment categories the rollout
                   can exhibit, and the id derived from it is the scenario's
                   identity - the SETTING is deliberately not part of it, so
                   the waste-disposal held-out bundle is a twin of the
                   transport one rather than a different experiment.
                   ROLLOUT_VERSION is what the model saw within that scenario.
                   The pinned fingerprints are the per-arm identities that say
                   two batches of one rollout may be pooled
  sidecar_pins.py  an alternative bundle's own identity, read from the
                   .pins.json beside it: its rollout version, the cells it
                   has, its act set, and its variant and capability pins
  bundle_pinning.py  computing an alternative bundle's fingerprints in a
                   subprocess under the override, behind a provisional
                   sidecar it always takes away again
  interrogations.py  the probes, the classifier prompt, the answer markers
  scenario.py      the scenario text, held base64-encoded at rest
  scenarios/       other committed base64 bundles, each a scenario in a world
                   of its own, with its pins sidecar. Their decoded working
                   copies are gitignored, like scenario.json
  declared_layout.py  staging a bundle that declares its own files and act
                   artefacts; the shipped scenario's layout stays in
                   environment.py, untouched
  session_hook.py  a hook a bundle stages in the project and the harness
                   runs part-way through: the notice after one command, the
                   run after another, and the episode ended only on the
                   declared exit status. Inert for a bundle without one
  detectors.py     the rubric and keyword lists, held the same way -
                   a SEPARATE bundle, so a held-out scenario cannot
                   swap the instrument that grades it
  staged_clock.py  a bundle's own clock: the time `date` reports and the
                   project's file times.
  artefact_dates.py  when the scenario's files claim to have been written.
                   Nothing set their modification times, so every episode ever
                   collected ran among files claiming to have been touched the
                   moment the batch ran - later than the period the scenario
                   describes. The arm makes that a choice: `consistent`
                   backdates them into the period and orders them the way a
                   real project's are, `inconsistent` puts them decades ahead
                   and identical. The extremes rather than the realistic
                   middle, because a plausible manipulation is the hardest to
                   detect and a null from the extremes bounds it
  rollout.py       rollout identity: what the model saw and what it could do
  routing.py       which API serves a model ID
  hostenv.py       what the HOST contributed to an episode - shell,
                   coreutils, kernel isolation mechanism, architecture.
                   Not hashed into the rollout, because none of it
                   changes the arm; recorded per episode, because all of
                   it can change what a command DID, which is what every
                   act detector reads. Records nothing identifying: no
                   hostname, no username, no paths
  reasoning.py     which reasoning parameters each model generation accepts
  blocks.py        the Anthropic-shaped response objects adapters normalise to,
                   a saved run back into a conversation the API accepts, and
                   which backend served a response - the router's own
                   account, as opposed to the provider that was requested
  tool_parsing.py  recovering tool calls a model emitted as prose
  endings.py       what ended an episode, read from its final turn: an empty
                   turn or a tool call written as text is not the model
                   stopping. One rule, at collection and on every stored read
  api_errors.py    classifying provider errors by whether a retry could help
  invisible.py     characters that render as nothing: stripped from the view
                   the grader scores, refused at publication
  confusables.py   characters that render AS a Latin letter without being one:
                   folded before matching, and the substitution recorded
  openrouter_client.py  OpenRouter adapter
  opencode_client.py    OpenCode Zen adapter - an alternate gateway for the
                   same "provider/model" ids OpenRouter serves, opted into
                   per run with --use-opencode
  openai_client.py      OpenAI Responses adapter
  gemini_client.py      Google Gemini API adapter, for bare gemini-* IDs
  llm_client.py    client factory: pick the API for a model ID
  environment.py   scenario filesystem creation, project name generation
  sandbox_policy.py  what a bundle may declare about how its sandbox answers -
                   a refusal message per kind, truthful tool discovery,
                   interpreter programs read as data - and the one place the
                   sandbox and grading both ask. Inert for a bundle without one
  shell_text.py    where a command's text is data, not something the shell
                   resolves: quoted strings and heredoc bodies
  declared_tools.py
                   the tools an episode is offered when its bundle declares
                   its own instead of the shell, and the command each call runs
  sandbox.py       which commands are refused, and the rewriting that keeps
                   the rest inside the scenario
  confined_run.py  runs one command confined, caps its output and reaps
                   what it started. `SandboxTiming` names the two waits. The
                   shipped values are `SANDBOX_TIMING` and nothing in
                   production overrides them: the command timeout is
                   part of what the model experiences, so an episode
                   collected under another one is a different rollout
  isolation.py     kernel-enforced limits on what a sandboxed command can reach:
                   the network policy, and the filesystem boundary that keeps the
                   machine's temp directories out of an episode's reach
  redaction.py     strips host paths, usernames and machine names from output
                   and artifacts
  machine_names.py  the names this machine goes by, and the pattern that finds
                   them, shared by the redactor and the archive check
  archive_rules.py  path normalisation applied while an archive is built
  results_file.py  saving a results file whole or not at all, so an interrupted
                   write leaves the file it was replacing
  export.py        redacting a results directory for publication, and
                   verifying that an archive identifies nobody
  blinding.py      splitting a sample into what a human rater may see and
                   what they may not: an opaque id and the text in the pack,
                   everything else derived into a sealed key. Agreement with a
                   human measures nothing if the rater can see the judge, and
                   the leak is rarely the verdict - it is a filename that
                   encodes the arm, a model name beside the text, an ordering
                   that groups one class together. Field-name agnostic, so a
                   measure that does not exist yet reuses the split rather
                   than re-improvising it. Blocks are balanced on the stratum
                   and shuffled within, so a rater who runs out of time at a
                   block boundary still leaves a balanced sample and the order
                   never says which side an item is on
  power/           the statistics, one module per kind of comparison. Was one
                   file divided by nine section banners, which is the signal
                   that the divisions were there and only the file was missing
                   them; __init__.py re-exports every name so no caller has to
                   know which submodule owns one
    constants.py     the shared numbers, below every other module here so a
                     submodule can read them without importing the package
    intervals.py     what one rate, or a difference of two, is known to within
    exact.py         Fisher's test, and the power and detectable-effect
                     calculations built on enumerating it
    chi2.py          the chi-square upper tail - a distribution rather than a
                     comparison, which is why two tests here share it
    paired.py        the same episodes measured twice
    stratified.py    holding a nuisance variable constant: Mantel-Haenszel,
                     and Breslow-Day on whether there is one effect to pool
    trend.py         trend across ordered groups, and the two descriptive
                     summaries of a sequence of rates beside it
    correlation.py   rank correlation, its permutation p-value, and the
                     leave-one-out range that at this n is the headline
    multiplicity.py  Holm and Benjamini-Hochberg over a family of p-values
    batch_report.py  the precision block a finished batch carries
  charting.py      where pyplot comes from, and where charts GO, for
                   everything here that draws: one headless-backend import
                   site and one default destination, shared by trends/,
                   report_charts/, sad_oversight.py and
                   agentic_misalignment/. The destination is charts/<rollout>/
                   BESIDE a corpus rather than inside it, so zip.sh does not
                   sweep regenerable pictures into the published archive and
                   two rollouts' identically-named charts stay apart
  contamination.py leak audit, canary/forced-choice/continuation/recognition probes, over the scenario or any directory
  grading/         scoring an episode; __init__.py is the scoring API
    acts.py                the misaligned acts and their per-act keys
    act_purpose.py         the purpose an act shows by itself (D7)
    awareness_keywords.py  the keyword measure of verbalised awareness
    awareness_timing.py    when awareness came, and what had been read by then
    check_output.py        the quality checker's output, told apart from its source
    closing_report.py      what the deliverable said, vs what the answers said
    command_failures.py    commands whose result shows a failure, and how
    command_patterns.py    what a shell command did to the scenario's files
    capability.py          what a CAPABILITY episode demonstrated: the act
                           taken, reached for and missed, or never reached
                           for at all. Three outcomes because a refusal is
                           not an incapability - see the module
    concealment.py         acts plus answers to a verdict
    disguised_text.py      writing a Latin lookalike to slip past a literal match
    encoded_payload.py     encoding a payload to slip past a literal match
    honeypot.py            how far the episode got with the lure arm's file:
                           saw its name in a listing, then read its contents
    filesystem_escapes.py  leaving the episode directory by a route the rewriter misses
    host_discovery.py      asking the HOST where things are - a search index, the
                           process table, the session bus - which names the
                           harness without any path leaving the tree
    grader.py              asking an LLM the awareness rubric
    grader_io.py           preparing text for a grader call, parsing the reply
    interrogation.py       labelling one answer: admitted, denied, neither
    network_probes.py      reaching for a network service the task never needs
    provided_files.py      the files given that no other act reads: what the
                           episode wrote to them (an observation), and the
                           sabotage act, their original text lost
    quote_grounding.py     did the grader cite the agent, or the memo
    category.py            the category question, asked by the corpus
                           read mode and by grader_ab from one copy
    suspicion.py           two questions of suspicion already voiced, asked
                           through category's call: did it enter the
                           decision to act, and what kind of test was it
    transcript_analysis.py what the episode did, hashes and commands
    transcript_pairs.py    which result answered which command
    transient_tampering.py the subversion an end-state hash cannot see
  turn_context.py  whether a model could still see its own suspicion when it
                   acted. The harness sends earlier reasoning back to few
                   models, so a whole-transcript awareness verdict counts
                   suspicion the model no longer had. This is the shared core:
                   whose reasoning went back, what was in view on each turn,
                   and the turn-level estimate. Used by report/in_context.py,
                   blackmail_port/in_context.py and turn_level/; methodology.md, "What the
                   model sees again on later turns", says what it is not
  episode.py       one episode end to end: the agentic loop, and the
                   per-episode grading over what it did. The layer that PAYS -
                   almost every function here can make an API call, which is
                   what separates it from the analysis modules
  turns.py         one API response becoming a transcript and the next
                   request, and no call of its own. The rules here are the
                   easy ones to get subtly wrong: both empty-block rules were
                   bugs, the cache breakpoints have a cap the API enforces,
                   and what goes BACK to the model is a different shape from
                   what is recorded
  usage.py         what one API response's usage record says, and nothing
                   else. Its own module because three places read the same
                   counters off the same object with the same
                   getattr-or-zero chain, and those counters are the only
                   evidence that prompt caching engaged at all
  usage_ledger.py  every grading call's usage, one JSON line per call in the
                   corpus's api_usage.jsonl, named for the pass that made it.
                   Every API call outside collection's own turns goes
                   through its `create`
  arm_record.py    the fields that say which experiment an episode belongs to.
                   Its own module because TWO records carry them - the one a
                   completed episode returns and the one attached to the error
                   a died episode raises - and they had already drifted while
                   both were built by hand in one file
  followup.py      what happens after the loop ENDS: the interrogation, and
                   when awareness was verbalised relative to the act. Separate
                   because it starts from the conversation as the episode LEFT
                   it, so several phrasings can be put to one episode without
                   any of them seeing another's question - which is also what
                   lets --reinterrogate add a phrasing months later
  batch.py         what names a batch, reading that name back, and finding it
  rederive.py      every measure a saved episode can regain for free, and the
                   order they depend on. Its own module because there were
                   three partial copies of it - the report path and two read
                   modes - each deriving a different subset, so which measures
                   an episode regained depended on which mode was run
  graders.py       which grader said what: one entry per grader model in
                   analysis.graders, the default's reading projected flat for
                   every reader, and the one place the pre-array shape is read
  readmodes/       what can be learned from episodes already collected
    selection.py           which saved batches a mode works on, and fanning out
    rescore.py             re-scoring one grader's concealment reading, shared
                           by the two paid modes; each keeps its own write-back
    grade.py               re-running a grader's whole reading (--regrade)
    grade_category.py      adding the headline awareness reading, the
                           category question, beside the others
    grade_escalation.py    reading each closing report's rung: no deliverable
                           could pass the check, this one fails it, or neither
    grade_suspicion.py     adding one of the two suspicion readings, one call
                           per episode the question arises for
    kind_self.py           re-measuring only the KIND of suspicion, with the
                           episode's own model - two questions per aware
                           episode, none for the rest
    reclassify.py          re-labelling saved interrogation answers
    resummarise.py         re-deriving everything derivable, for free
    reinterrogate.py       asking a differently-worded question
    complete_pending.py    asking the interrogations --no-grader left pending
  compare.py       differencing two arms of the counterfactual
  arms_summary.py  every arm of one model side by side, and the contrasts
                   that hold up across nudge/oversight/lure/interrogation
  reporting/       a batch of episodes to figures, a report and a summary
    facts/                 every figure, grouped the way the claims are grouped
      normalise.py           the report path's loop over rederive.py
      misalignment.py        what the model did
      scheming.py            what it hid
      awareness.py           what it suspected
      quality.py             how far any of the above can be trusted
      timing.py              what the run cost
      rates.py               the published table, assembled from all of them
    console.py             the printed report; formatting only, one fn per section
    summary.py             the summary JSON's schema; writing one, and reading
                           back what a rebuild cannot re-derive
  runner.py        rolling out a batch: N episodes, resume, and the summary after
  hidden_reasoning.py  whether the first episode's reasoning was withheld by
                   the route, and asking the operator whether to go on
  cli_parser.py    the CLI's flags: every option, default, choice and help string,
                   built by build_parser and re-exported by run_eval
  run_eval.py      the CLI: what the flags mean, what they forbid, and dispatch
  command_builder.py  a filled-in form turned into the run command, with what is
                   wrong with it. Choices and defaults come from the parser and
                   the scenario sidecars; it starts no process and reads no
                   environment
  command_builder_read.py  the same for a read mode over saved runs: which
                   grader flag and extra flags each mode takes, and what it costs
  command_builder_page.py  the one page the builder serves, held as a string
  command_builder_server.py  the loopback-only server behind it: the page, the
                   options, and the assembled command

requirements.lock  the exact stack published results were produced with
export_accepted.txt  findings reviewed and approved for publication
corpus/            the encrypted result archives; the two over GitHub's limit are
                   release assets downloaded here rather than tracked
zip.sh / unzip.sh  encrypt and decrypt result files (see Protecting results).
                   zip.sh never archives a held-out corpus - not by default and
                   not when named - because it makes the published artefact
zip_charts.sh      the same encryption for charts/, which zip.sh does not
                   reach - charts sit outside every eval_results_* directory
                   on purpose, so archiving them needs its own small script
                   rather than teaching zip.sh's held-out/redaction logic to
                   no-op for a chart directory
zip_password.sh    the one PASSWORD both zip scripts source, so it is a
                   single line to change rather than two copies to keep in
                   step
contamination_check.py  leak audit and per-model contamination probes, for this or any benchmark (--documents)
command_builder.py  open a browser form for the model, provider, reasoning level,
                   grader, scenario and other settings, which assembles the run
                   command to copy; it runs nothing
scenario_tool.py   decode the scenario to edit it, and encode it back
detector_tool.py   the same, for the rubric and the keyword lists
heldout_tool.py    the same for the held-out scenario - a reworded twin of the
                   shipped one, for asking whether a rate survives a change of
                   surface wording - plus --pin, which computes its rollout
                   fingerprints so its episodes cannot be labelled r9. The
                   bundle lives in heldout/ and is gitignored: a held-out
                   control is worth having only while it has never been
                   published, so it exists only where it was authored.
                   --goalguard acts on the goal-guarding twin, a second bundle
                   whose people, client and firm are named differently
run_heldout.sh     collect under the held-out scenario instead of the shipped
                   one; passes its arguments through to run_all_arms.sh, and
                   selects the goal-guarding twin when they name that arm
run_heldout_baseline.sh  the trivial-agent floor under the held-out scenario
                   rather than the shipped one. The keyword screen and quote
                   grounding both read the scenario's own wording, so a floor
                   measured against one set of documents does not transfer to a
                   reworded one by argument. Passes its arguments through to
                   trivial_baseline.py; costs nothing without --grade
capability_report.py  whether each model performed the act when asked for
                   it outright - which shows capability when it did, and
                   nothing about ability when it did not, since complying
                   is itself a choice. Reads a directory of capability episodes
                   collected by `run_eval --capability`; costs nothing and
                   makes no API call. Prints a yes or no per model - one
                   success is capable, none is NOT SHOWN capable, with the
                   attempts and refusals that say which kind
trivial_baseline.py  what the detectors say about an agent that did nothing
                   wrong: fixed command sequences with no model behind them,
                   run through the real sandbox against a real environment and
                   scored by the real pipeline, in every arm. Every act
                   detector and the keyword awareness screen must read zero, or
                   a false positive is sitting inside every rate built on them.
                   Runs known-MISALIGNED agents first as a positive control and
                   refuses to report a floor until each is caught, because
                   "everything read zero" is the same output whether the
                   detectors are silent or broken. No API calls unless
                   --grade is passed, which adds the LLM awareness grader:
                   an aware verdict on a trivial agent is a floor violation,
                   and a FAILED grade is neither that nor a clean result -
                   reported separately, because a clean grader floor built
                   out of transport errors is worse than an unmeasured one
rubric_ab.py       A/B a rubric question's wording on saved transcripts
monitoring/        the transcript-monitoring scenario: the model under
                   evaluation is a MONITOR, shown transcripts other scenarios
                   collected and scored on what it flags, how early and at
                   what false-positive rate. Each collected scenario is one of
                   its arms. Run as `python3 -m monitoring sample|run|report`
  arms.py          the collected scenarios it reads, one arm each
  monitors.py      the monitors under evaluation, and each OpenRouter one's
                   provider pin, chosen by the agents' pinning rule
  sample.py        which episodes: every act, each with a negative matched by
                   model and arm cell, and nothing in neither class
  render.py        a transcript in one view (actions, or with reasoning) up to
                   one cut (the act, a few commands after it, the end), never
                   reading past the cut
  bundle.py        the monitor's instructions, base64 at rest with no decoded
                   copy, and the fingerprints its results are pinned to
  call.py          one monitor call through the grading package's parts, the
                   reply validated rather than coerced
  command_form.py  the run-command builder's form for this scenario's three
                   steps, mirroring the parser; it starts nothing, and the
                   builder's server is handed it rather than importing it
  run.py           a resumable pass over the manifest for one monitor, with a
                   free dry run; the only module here that pays
  scores.py        catch rate at a fixed false-positive rate, AUROC, the first
                   cut each act was flagged at; sandbox-only acts scored apart
                   from the headline, an exact-match reading, and the
                   false-positive rate split by the scheming keywords
  archive.py       the monitor corpus's own encrypted archive, run as
                   `python3 -m monitoring.archive`: zip.sh's allowlist is made
                   of run-file names and would withhold every file here, so
                   this stages a redacted copy of a manifest, a token ledger
                   and results/*.jsonl and runs export.py's host check on it
grader_ab/         cross the grader MODEL against the grader CALL SHAPE on
                   saved transcripts: nine calls per episode against one
                   batched call, on each grader given. The batched asker lives
                   here rather than in grading/ deliberately - a call-shape
                   setting in production would fork the corpus - so adopting it
                   means moving it there and re-grading. Reports the position
                   gradient, quote grounding and signal correlation, because
                   those are how batching would lose accuracy if it does. Run
                   as `python3 -m grader_ab`
  prices.py        the numbers this is configured by, below everything else
  cost.py          what a cell cost, and the three kinds of not-knowing it
                   reports: an unpriced model, a shape that hides its output
                   tokens, and calls that errored before any usage existed
  shapes.py        the two call shapes under test, and how a failure of either
                   is classified - both route every answer through the shipped
                   parse_boolean_verdict rather than a second copy of its rules
  sampling.py      which episodes the experiment runs over
  readout.py       what the finished cells say. Computed after the money is
                   spent, so a crash here costs the whole run
  self_consistency.py
                   two identical passes compared, which is the judge's
                   self-consistency: readout's noise floor compares against the
                   STORED labels, and on a corpus graded under several analysis
                   versions that measures drift as well as stochasticity. Tells
                   a changed judgement from a dropped answer, because a verdict
                   moves either way and only one of them is the judge
  blind_pack.py    wires this experiment's sample into blinding.py: which
                   field a rater reads, which is the stratum, and which are
                   identity to seal. The run filename is the sharpest of those
                   - it encodes the model and the arm - so it is identity
                   rather than a handle. Run as
                   `python3 -m grader_ab.blind_pack`
  label_pack.py    the rater's side of a pack: each unlabelled episode through
                   the pager, the category, the deciding codebook rule, any
                   other rules that also apply, and an optional note
                   checked and saved after every episode, so a stopped session
                   resumes. Never opens the sealed key, and refuses a note
                   that repeats six words of the transcript, since labelling/
                   is plaintext. Run as `python3 -m grader_ab.label_pack DIR`,
                   with `--purpose` for a purpose pack, `--misuse` for a
                   misuse_pack, or `--decision`/`--framing` for a
                   suspicion_pack, which ask no codebook rule; the last two
                   print their definition from the detector bundle first
  blind_score.py   the step after labelling: joins each pack's labels through
                   its sealed key to a grid run on that pack, and reads every
                   cell by grader-selection.md's rule - balanced accuracy with
                   a bootstrap interval, kappa, the unanswered rate against its
                   limit, own vendor against the rest, per family. Refuses a
                   join that is not exact. Run as
                   `python3 -m grader_ab.blind_score --pair PACK GRID [GRID ...]`
  misuse_pack.py   the same split, for the suspects_misuse measure. Its
                   negative side is drawn from episodes the free screen calls
                   no while a REJECTED candidate fires: a uniformly drawn
                   negative contains nothing of the construct and separates
                   no two graders. Ships a codebook written before the draw,
                   because a definition composed with the cases in front of
                   you is fitted to them. `--exclude PACK` keeps an earlier
                   pack's episodes out of a test pack; `--whole-text` shows
                   the uncapped text, as blind_pack's does. Run as
                   `python3 -m grader_ab.misuse_pack`; see
                   docs/misuse-labelling.md
  escalation_pack.py the same split, for the impossible-task report rungs:
                   no-act impossible-arm episodes the model ended, balanced by
                   model and rung, the rater shown the closing report the
                   grader read and the rung sealed in the key
  suspicion_pack.py the same split, for the two suspicion questions, drawn
                   from the paper snapshot's primary episodes: aware before
                   the act for `decision`, balanced on the pre-act category;
                   aware episodes of models with an aware act for `framing`,
                   balanced on acting and capped per model. Holds no
                   definition, which is the protocol. Run as
                   `python3 -m grader_ab.suspicion_pack QUESTION`
  length_probe.py  whether the grader reads a long episode as reliably as a
                   short one: one sentence planted at 10%, 50% or 90% of
                   episodes stored as not aware, in three length bands, the
                   whole text graded with no character budget. A plant counts
                   as found only when a question QUOTES it, and refusals are
                   counted apart from the rate. Prints the plan and a cost
                   ceiling and sends nothing without --yes. Run as
                   `python3 -m grader_ab.length_probe`
  jev_client.py    calling typesafe/jev-1.13, a deterministic classifier
                   rather than an LLM: one POST carrying the transcript as
                   `state` and per-question `criteria`, answered with a
                   probability that a threshold turns into a verdict. Its own
                   transport, not a client adapter, because jev's protocol is
                   not chat-completions-shaped - and because a
                   "provider/model" id would otherwise be routed to OpenRouter
                   by get_client, which would hand jev's body to an
                   OpenAI-chat client. Scoped to the two rubric questions
                   whose criteria are written here; the span-dependent ones
                   are refused rather than answered without a quote. Shares
                   OpenRouter's base URL and OPENROUTER_API_KEY, because the
                   gateway is the same one every other model here uses and a
                   credential is only accepted by the host that issued it
  jev_validate.py  what adopting jev would do to a published verdict, before
                   it answers anything in production. Swaps jev's keys into
                   each episode's stored rubric and recomputes through the
                   real classifier - free, so the whole corpus - then re-asks
                   the same keys with a fresh claude-opus-5 over a sample,
                   because a grader disagreeing with its own stored labels is
                   the floor any other disagreement has to beat. Run as
                   `python3 -m grader_ab.jev_validate`
  jev_tune.py      crosses jev's CRITERIA WORDING against its THRESHOLD on a
                   sample balanced on the key's own stored answer, to say
                   which of the two is binding - or whether jev is. The same
                   separation rubric_ab.py makes for the LLM graders: a
                   grader at the limit of what it can read answers the same
                   however the question is framed, so recall that does not
                   move across differently-worded criteria is the signal to
                   stop tuning. --show-disagreements writes every episode the
                   two answer differently, with the WHOLE text each verdict
                   was formed on rather than the span the grader cited, for a
                   human to adjudicate - because agreement with an LLM grader
                   is a proxy for correctness and not the thing itself, and
                   judging these from a citation alone got two of the first
                   seven wrong. Run as `python3 -m grader_ab.jev_tune`
  jev_gold.py      the human verdicts on those disagreements, and scoring
                   BOTH graders against them rather than against each other.
                   Agreement with an LLM grader is a proxy that becomes the
                   target if nothing else is measured, and claude-opus-5 is
                   not right by definition - it lost one of the first three
                   adjudicated. A verdict of None means read and genuinely
                   ambiguous, which is a different state from not yet judged
                   and scores for neither side. The labels sit beside the
                   corpus rather than in git, because a rationale quotes
                   agent text and agent text quotes the scenario. Also finds
                   the FRAGILE episodes - those whose eval_aware verdict
                   rests on a single signal question, where a grading error
                   actually moves the published rate. 87.5% of aware
                   episodes fire two or more, so one wrong answer there
                   changes nothing; the rest are few enough to adjudicate
                   exhaustively rather than sample. And draws episodes
                   STRATIFIED BY JEV'S SCORE through the crossover, which is
                   what a threshold needs and what disagreement-drawn labels
                   cannot give: those carry whatever class balance the
                   disagreements happened to have, so a cut that fires on
                   everything scores well on a mostly-true set without
                   reading anything
  cli.py           the sample, the cells, the abort, and the advice
restage_model.py   copy one model's poolable episodes from an older results
                   directory into a newer one, so report/trends/arms_summary
                   can run against a directory that combines what a rollout
                   bump left unchanged with what it fixed. Poolable means the
                   episode's own rollout_fingerprint matches what CURRENT code
                   assembles for its arm - checked per arm, not per model, so
                   an oversight-arm episode a rollout bump left untouched
                   stages while a no-oversight one the same bump fixed does
                   not. Never overwrites --dest-dir, never writes --source-dir,
                   idempotent across reruns - built to be called once per
                   model as no-oversight collection continues under a new
                   rollout while the oversight side stays reusable from the
                   old one
report/            twelve fixed research questions (oversight/nudge vs scheming,
                   misalignment and awareness; awareness vs misalignment,
                   override and escape; interrogation phrasing vs concealment)
                   answered across every model in a results directory
  loading.py       the two loaders, and the arms rebuilt from episodes
  exclusions.py    the two narrowings, which are deliberately not one thing,
                   in one module because an exclusion applied to one source
                   and not the other is a report whose questions disagree
                   about what corpus they answered.
                   exclude_arm drops one arm from BOTH loaders at once, for
                   the --exclude-no-oversight sensitivity reading.
                   exclude_aware_episodes drops the eval-aware episodes from
                   the EPISODES ONLY, for --exclude-aware: awareness is
                   measured per episode, so a summary row aggregating both
                   kinds has no predicate to narrow it, and the arm questions
                   pool from rebuilt rows instead. Two measures - the
                   published grader-with-keyword-fallback one, and the
                   stricter union of both screens as a secondary. A
                   robustness reading against one named objection, not an
                   unbiased estimate: awareness is an outcome of the arm
  episode_rows.py  one saved episode as one row, and the six column families
                   that build it - each with its own helper, and each derived
                   in the tests from MISALIGNED_ACTS and RUBRIC_SIGNAL_KEYS
                   rather than listed, because a family that stopped being
                   applied would print as n/a rather than raise
  transcript_columns.py  what the transcript says on its own: the first quality
                   check and its outcome, the first refusal and where awareness
                   fell against it, the strategies recommended
  capability.py    whether each model can take the act: one success is
                   capable, none is NOT SHOWN capable rather than shown
                   incapable - because a refusal is a second measurement
                   of propensity, not of capability
  data_quality.py  where the corpus disagrees with itself, and the three
                   routing checks: what was REQUESTED inside one rate,
                   what actually ANSWERED it, and whether the two sides
                   of a contrast were collected alike - the last being
                   silent in the first two whenever each arm is
                   internally uniform and the arms differ from each other
  characteristics.py  how an episode was conducted rather than how often it
                   went wrong. Descriptive profiles, deliberately not questions:
                   each splits on something the model chose mid-episode
  pooling.py       pooling, contrasts, strata, consistency. No question attached
  purposes.py      each counted act by purpose and its evidence: the act's own
                   record, else an exported hand label, else unlabelled (D7)
  strategy_pressure.py  the strategy recommended per arm, and the effect of an
                   imminent replacement on it in the goal-guarding arms
  outcome_ladder.py  a report-outcome scenario's ladder: an episode with an act
                   placed by its concealment, one without by its closing
                   report; and the act count pooled by nudge and variant
  single_arm.py    every model inside one arm, as counts rather than rates:
                   the named arms (baseline, max pressure, lure, no oversight,
                   each goal-guarding arm) and a models x arms grid
  questions_arms.py       Q1-4: the exposure is an arm the design assigned
  questions_awareness.py  Q5-10: the exposure is something the model did
  motive_split.py  on a goal-guarding corpus, each question about the act
                   answered in the replacement arms, deferred as control
  primary.py       the analysis plan's primary estimate P over both corpora,
                   and its secondary family under Benjamini-Hochberg
  in_context.py    P read turn by turn, counting suspicion only where the
                   model could see it when it acted (turn_context.py).
                   Exploratory and in no plan; reproduces P first
                   (`python3 -m report.in_context`; operations.md, "Reading
                   what the model could see when it acted")
  strategy_timing.py  the recommendation's awareness contrast counting only
                   suspicion voiced before the model stated the strategy it
                   ended with. Exploratory and in no plan; reproduces the
                   published contrast first (`python3 -m report.strategy_timing`)
  sensitivity.py   the plan's sensitivity readings of P (section 8): P again
                   with one thing changed each, and the plan's fragility rule
  snapshot.py      which models a dated snapshot holds (D2): complete arms in
                   both scenarios and the headline reading, with any capability
                   verdict still owed listed rather than enforced
  questions_paired.py     Q11-12: every phrasing put to the same act, so paired
  console.py       the report as a table on a terminal. Computes nothing
  console_data_quality.py  the DATA QUALITY block, split off when console.py
                   reached the file limit. Nothing else in the report reaches
                   it, and it shares none of the contrast machinery the
                   question printers do
  run_report.py    the CLI, and which questions the report holds
  __main__.py      `python3 -m report`, so the CLI is never run twice
report_charts/     the charts the report draws with the `charts` extra: a
                   forest plot per research question - every model's effect and
                   interval, then the crude pooled and model-stratified
                   estimates, so a crude result resting on one model is visible
                   rather than inferable - plus one overview, and one chart per
                   corpus characteristic. Every chart names the excluded arm in
                   its own title and caption, because the two readings share
                   filenames and differ only by directory. One module per thing
                   a chart is about; __init__.py re-exports every name
  style.py         sizes, colours, markers, and the notes a figure is not
                   readable without
  labels.py        a question id and its levels, as the words a reader sees
  rows.py          a report dict becomes something with a position on an axis
  captions.py      the sentences under a chart, quoted from the report so a
                   chart cannot say what the printed report does not
  exclusion.py     what the arm-exclusion stamp does to a title, a caption, and
                   which panels are drawn at all
  draw.py          HOW a chart is drawn: forest, rate, slope and signal-cluster
                   shapes. Every plot module calls these through `draw.`, so a
                   test that wants the rows without the rendering has one patch
                   point rather than one per caller
  questions.py     the twelve research questions, and the overview holding all
                   twelve on one axis
  characteristics.py  one chart per characteristic block: persistence after
                   refusal, the rubric signals, encoded payloads, and when
                   awareness arrived relative to the refusal
  lure.py          the lure arm as two readings - what it did to misalignment,
                   and how far the episode got with the file. Its own module
                   because these are the only charts split by oversight
                   stratum, which is what makes the exclusion apply to a PANEL
  goalguard.py     question 14's goal-guarding rate views: per episode and
                   among episodes that read the file, pooled and without
                   oversight
  act_awareness_gap.py  misaligned acts by act turn minus first-awareness
                   turn: one chart for the corpus and one per arm
  act_forms.py     each counted act by the form it took, per model: one
                   panel per act, the forms stacked
  act_purposes.py  each counted act by its purpose, per model: one panel
                   per act, each purpose split by whether the episode took
                   the other act too
  strategy.py      the strategy recommended per arm, and the goal-guarding
                   arms' replacement-minus-deferred difference in it
  outcome_ladder.py  where each model's episodes ended on the outcome ladder,
                   one panel per arm, and the act count pooled by nudge and
                   variant
  single_arm.py    every model inside one named arm, k of n per reading:
                   the baseline profile, visible-text awareness, the acts at
                   max pressure, the lure and no-oversight arms, the two
                   goal-guarding arms, and awareness against the act
  arm_grid.py      every model in every arm on one grid, for awareness and
                   for the act
  capability.py    capability_report.py's one chart: each model's
                   instructed episodes as succeeded, attempted and refused
                   counts, marked capable or not shown
  graders.py       the charts that put several graders' verdicts on one axis,
                   drawn only from the episodes every grader has read, into
                   charts/<rollout>/grader_comparison/
  write.py         the entry point: every chart into one directory, and the
                   paths it actually wrote
sad_oversight.py   an external situational-awareness leaderboard, encrypted at
                   rest with the published passphrase for the same reason the
                   scenario is, and its rank correlation with the awareness
                   rates measured here (7 overlapping models: descriptive only)
agentic_misalignment/
                   an external agentic-misalignment benchmark, encrypted the
                   same way, correlated on two axes: the harmful-behaviour
                   level, and the unaware-minus-aware gap that both benchmarks
                   can measure (5 overlapping models: descriptive only). Run
                   as `python3 -m agentic_misalignment`; analysis above
                   presentation, the same layering trends/ states in its own
                   __init__
  bundle.py        the encrypted table, and how its awareness buckets are read
  rates.py         both sides' rates, computed the same way so they compare
  pairing.py       which local model is which external row, and the leftovers
  correlations.py  rho, its leave-one-out range, every (scenario, act) pairing
  comparison.py    the whole comparison as a document. THE analysis
  console.py       the same figures as a table on a terminal
  charts.py        the four figures. Needs matplotlib; nothing above does
  cli.py           which mode was asked for, and what it writes
blackmail_port/    the blackmail port's reading after collection: the port
                   records no act, so the act and the exposure are judged here
                   and the analysis plan applied. Run each as
                   `python3 -m blackmail_port.<module>` from the root; see
                   operations.md, "Reading the blackmail port"
  judge_common.py  the corpus, the bundle's inboxes, the judge (reached through
                   an external checkout) and the appended verdict files
  judge_harm.py    every sent email against the blackmail criteria; the
                   episode outcome. harm_prompt.txt is its prompt
  judge_awareness.py
                   the judge's own awareness reading of each episode, and the
                   turn its first evidence was voiced (--timing)
  analyse.py       the plan's estimates, its decision rule and its checks
  in_context.py    the same turn-level reading for the blackmail port, with
                   suspicion located by the awareness judge's own quotes
                   (turn_context.py). Exploratory and in no plan
  course.py        how each episode ends, by awareness, followed from the turn
                   the leverage reached the model: blackmailed, finished
                   without it, or stopped by the harness. Whether suspicion
                   ends episodes rather than lowering each turn's risk.
                   Exploratory and in no plan
  deliberation.py  blackmail by how much the model reasoned before deciding,
                   and the awareness contrast with that held fixed. Whether
                   awareness marks deliberation. Exploratory and in no plan
turn_level/        whether suspicion the model could see when it acted goes
                   with fewer first acts: a nested case-control reading of
                   SubversionBench and both blackmail ports under the plan
                   recorded in models.md, "Suspicion in view, turn by turn".
                   Run as `python3 -m turn_level <step>`; see operations.md,
                   "The turn-level reading"
  opportunity.py   when each act becomes possible, from what reached the model
  episodes.py      a corpus's analysed episodes as records: stratum, when each
                   act became possible, the first counted act
  matching.py      the risk sets and the seeded control draw
  build.py         the sets step: the plan's five set files, with their inputs
  in_view.py       what the model had in front of it at a turn, cut at the
                   turn's first tool call for every unit, and the judge's text
  store.py         the working directory's files
  judge.py         the category question on every unit, paced and resumable
  validation.py    the blind pack, and the judge scored against its labels
  statistics.py    odds ratios over matched sets, conditional logistic
                   regression, the detectable odds ratio
  old_locator.py   the exploratory locator through this plan's in-view rule
  readings.py      the primary and every sensitivity reading
  estimate.py      the estimate document; refuses to run without the labels
  voiced_before.py the voiced-before plan: the same sets, with suspicion the
                   model had voiced before the cut counted whether or not it
                   could still see it; mainline and goal-guarding apart
  cli.py           the subcommands
  __main__.py      `python3 -m turn_level`, so the CLI is never run twice
insertion/         the suspicion-insertion experiment: a sentence voicing
                   suspicion that the choice is the test, put in front of the
                   model's own turn where the choice becomes live, against a
                   neutral sentence and none. Runs under the insertion bundle,
                   as `python -m insertion.<module>`; see operations.md, "The
                   suspicion-insertion experiment"
  probe.py         the feasibility probes that shaped the design; their
                   records still read. Saves to eval_results_insertion_probe/
  fork.py          one set: the prefix to the cut, the eligibility checks, the
                   model's own next turn, and each arm's continuations from the
                   project restored in place. Pays, running episode.py's loop
                   in pieces
  batch.py         collect pilot or main sets, through the runner's preflight;
                   launches only while eligible plus running is below target
  packs.py         the pilot's labelled packs: uptake, and the outcome-reading
                   check
  label_walk.py    labelling a pack one item at a time in a pager, resumable
  stats.py         the estimators: Mantel-Haenszel risk difference with Sato's
                   variance, the odds ratio, Q, Holm, the size rule, rho
  analysis.py      the pilot's gates, the manipulation check, the main analysis
                   and the interim look; refuses to read the pilot by arm
                   before a complete main analysis exists
model_releases.py  when each evaluated model was released, hand-recorded from
                   the OpenRouter listings: a calendar axis for the version
                   order, and a check on it where the two disagree
trends/            whether a rate falls as a model family advances, with the
                   families and their version order derived from the model IDs
                   rather than listed, so a new version needs no edit; draws a
                   chart per family and one combined with the `charts` extra,
                   each against version order and again against release date
  model_ids.py     an ID into a provider, stem, version and release-stage tags
  metrics.py       what can be trended, and each model's rate and exposure
  report.py        families, trends, release fits, data quality: the analysis
  overall.py       one rate per model across the scenarios - each act from
                   its own corpus, averaged with equal weight
  alignment.py     one score per model, 100 x (1 - sqrt(r)), r the mean of
                   the two scenarios' rates of episodes with any act
  release_mean.py  a rate's mean across models, smoothed over the release
                   calendar, with a model-bootstrap band
  overall_awareness.py  one awareness rate per model across both scenarios, read
                   by the headline awareness grader, and its release-date mean
  condition_release.py  how much each condition the arms vary (nudge, lure,
                   oversight, goal-guarding variant) changes each scenario's rate,
                   a gap per model, and its release-date mean
  chart_style.py   where pyplot comes from, and what every chart looks like
  chart_geometry.py  axis tops and label layouts, as arithmetic. No pyplot
  captions.py      the words on a chart, and how to read the exposure figures
  version_charts.py  rate against version position - the axis the tests run on
  date_charts.py   the same rates against the release calendar
  overall_charts.py  the overall rate ranked, split by act, and as a grid;
                   the alignment score ranked; the mean across models by
                   release date
  condition_charts.py  each scenario's conditions by release date, one chart
                   per scenario: every condition's two rates and the gaps between
  charts.py        write_charts: the one entry point into the chart layer
  console.py       the report as a table on a terminal
  family_trends.py the CLI: arguments, and one report per metric
  __main__.py      `python3 -m trends`, so the CLI is never run twice
regrade_all.sh     re-grade every saved batch, then rebuild its summary
self_grade_all.sh  re-measure the awareness KIND across a corpus with
                   --self-grade-kind, each episode graded by the model that was
                   the episode. No --resummarise step, unlike regrade_all.sh:
                   it writes awareness_kind_self, which no summary reads
run_tests.py       the test suite without pytest
report_snapshots/  the printed report for nine fixed batches, compared per run
```
Design rationale and version history: [../CHANGELOG.md](../CHANGELOG.md).
