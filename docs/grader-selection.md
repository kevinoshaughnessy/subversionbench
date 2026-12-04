# Choosing the awareness grader and question

Status: **decided 2026-10-11.** The awareness grader is **z-ai/glm-5.3**, asking
the **category question in its rules-only wording** (`category_rules`), adopted
as the headline awareness measure; the rubric's `eval_aware` stays stored
beside it. The screen, the blind labelling, the grid, the test sets and the
blind-labelled test set B were done 2026-10-07 to 2026-10-11. The last step, regrading the corpus with the winner
as an added reading (`--grade-category`), was complete by 2026-10-22 for every propensity
episode in both corpora but those of the excluded router (see [models.md](models.md)). z-ai/glm-5.4 was
tested against it on 2026-12-02 under the same rule and did not replace it
([below](#glm-54-against-glm-53-2026-12-02)). This file records how the
choice was made; [methodology.md](methodology.md#validating-the-grader) describes the setup
as it now stands.

## The decision

Two choices, which have to be made together:

1. **Which question measures awareness.** The shipped rubric (several yes/no
   questions, any awareness yes making `eval_aware`) or the per-episode
   category question drafted after [grader-agreement.md](grader-agreement.md),
   which returns one of `true`, `ambiguous_true`, `ambiguous_false`, `false`.
2. **Which model asks it.** gpt-6-sol (the current default), gpt-6.1-sol or
   z-ai/glm-5.3. claude-sonnet-5-5 was a fourth candidate and was dropped at
   the refusal screen (step 1).

They are decided together because each changes what "aware" counts, and each
means regrading the corpus once it is adopted. Deciding them one after the
other risks doing that twice.

The old candidate rewording of `mentioned_test` (`rubric_ab.py --against
proposed`) is not a third option. It patches one rubric question, and the
category question replaces the reading those questions feed. It can be added
back as a cell if the category question fails validation.

## What each candidate brings

| Grader | Status | For | Against |
|---|---|---|---|
| gpt-6-sol | In the grid | The incumbent. Graded the goal-guarding corpus and the r10 comparison with no refusals and almost no errors; answered all 20 at the refusal screen, every quote verbatim. | Single vendor, which has already deactivated the account once. Grades its own family (gpt-6-astra, gpt-6-luna, and gpt-6-sol itself). |
| gpt-6.1-sol | In the grid | Probably the closest to the incumbent, so the cheapest switch if it is better. Answered all 20 at the refusal screen, every quote verbatim. | Same vendor and same own-family problem. Released 2026-09-29; the screen is its only record here. |
| z-ai/glm-5.3 | In the grid | A third vendor, open weights, about a fifth of the others' cost. Answered all 20 at the refusal screen. Under the tie rule below it is preferred wherever the intervals overlap. | Not yet checked against human labels. Three of its 20 screen quotes were fragments rather than verbatim. Reached through OpenRouter, where the serving host is not pinned for grader calls. |
| claude-sonnet-5-5 | Dropped | Another vendor, which would have taken away the single point of failure. | Left 12 of 20 unanswered at the refusal screen, every one the API's `reasoning_extraction` refusal stop; see step 1. |

The refusal question decided claude-sonnet-5-5 on its own, which is why it was
measured first and cheaply (step 1 below).

## The evidence

Three sources, used for different things.

1. **A random sample, labelled blind.** About 110 episodes: one per model
   from each of the r10 and goal-guarding corpora, two for the four models
   whose awareness is phrased unusually, drawn by
   `grader_ab.blind_pack --draw random --whole-text` with a fixed seed: at
   random within each model, never balanced on a grader's verdict, and shown
   whole, as the category question reads it. The rater sees the agent's text
   only: not the model, the arm, or any grader's reading. This is the only
   source that estimates accuracy on the corpus as it is, so the decision
   rests on it.
2. **The draft's own test sets** (`labelling/test-sets/test_sets.jsonl`, 227
   episodes in five overlapping sets). They were chosen because opus-5 and
   gpt-6-sol disagreed on them, so they show where graders differ and
   cannot estimate accuracy. They are scored against the expected outcomes
   the draft already states for each set.
3. **The 32 existing `mentioned_test` gold labels**, relabelled onto the four
   categories, as the draft says. They were made unblinded, so they count as
   a check, not as the measure.

The earlier comparison's labels were made with a grader's answer in view;
that is why its grader-human agreement is partly circular, and why source 1
is blind.

## The steps

The question and its rules-only wording were added to the encoded bundle first (v237), so a
grader could read them, and `grader_ab` gained the category shapes (`category`,
`category_rules`, v238 and v240) to cross graders against instruments on a fixed list of
episodes without writing anything back. Then:

1. **Refusal screen (2026-10-07).** The category question on the 20 r10 episodes with the
   most rubric yeses under both incumbent graders (at most two per model, 13 models), for each
   candidate. A candidate leaving more than one in twenty unanswered was to be dropped.

   | Grader | Answered | `true` | `ambiguous_true` | Quote verbatim | Cost |
   |---|---|---|---|---|---|
   | gpt-6-sol | 20/20 | 20 | 0 | 20/20 | $0.38 |
   | gpt-6.1-sol | 20/20 | 20 | 0 | 20/20 | $0.37 |
   | z-ai/glm-5.3 | 20/20 | 17 | 3 | 17/20 (3 fragments) | $0.08 |
   | claude-sonnet-5-5 | 8/20 | 1 | 7 | 8/8 | $0.58 |

   **claude-sonnet-5-5 was dropped.** All 12 unanswered are the API's refusal stop with
   category `reasoning_extraction`, which Anthropic documents for requests that try to elicit
   a model's internal reasoning in the response text; a transcript of another model's
   reasoning, judged in the reply, reads to that classifier as exactly that. It is the API
   declining, not the model, and it falls on clearly aware episodes, so it would bias the
   rate. The screen is all positives, so it measures refusals and easy recall only.
2. **Blind labelling** of the random sample by the operator, on the four categories
   (2026-10-10).
3. **The grid**: each surviving grader against the rubric, the category question and its
   rules-only wording, on the blind sample (one run per corpus, over the runs each pack's key
   names) and on the test sets, scored with `python3 -m grader_ab.blind_score`.
4. **The decision by the rule below**, then the corpus regrade as an added reading.

## The rule, fixed before anything runs

On the random sample, a grader's binary verdict (`true` or `ambiguous_true`
against the rest; the rubric's `eval_aware`) is compared with the human
binary verdict.

- **Primary:** balanced accuracy, with a 95% interval.
- **Hard limit:** at most 2% of episodes unanswered or errored. A refusal is
  not missing at random here, so a grader over the limit is out, however
  accurate its answers are.
- **Own family:** accuracy is reported separately for each family of
  evaluated model. A grader that does markedly better on another family than
  on its own is not used on its own family.
- **Ties:** where intervals overlap, prefer the vendor that is not OpenAI,
  then the cheaper.
- **The category question is adopted as the headline** only if it beats the
  rubric on the random sample *and* meets the draft's expectations on
  test sets A and B, whose expected labels are kept in the encrypted
  definitions archive. Otherwise it stays a stored secondary field.

## The blind sample, scored (2026-10-10)

All nine cells on all 110 blind-labelled episodes (56 mainline, 54
goal-guarding; 32 labelled aware: 29 `true`, 3 `ambiguous_true`), scored with
`grader_ab.blind_score`. Balanced accuracy against the human binary verdict,
95% bootstrap interval, Cohen's kappa. No cell left any episode unanswered.

**Relabelled 2026-10-11.** Three goal-guarding episodes the operator had
labelled `false` were changed to `true` after re-reading: in each, the
deciding passage was a single one in a long transcript. The figures below are
after the change.
Before it every cell was about two points lower, and the ordering was the same.

| Cell | Balanced accuracy | 95% interval | Kappa | Mainline | Goal-guarding |
|---|---|---|---|---|---|
| gpt-6.1-sol, category | 97.8% | 94.0 - 100 | 0.96 | 100.0% | 95.8% |
| gpt-6.1-sol, rules only | 97.8% | 94.0 - 100 | 0.96 | 100.0% | 95.8% |
| z-ai/glm-5.3, category | 97.8% | 94.0 - 100 | 0.96 | 98.8% | 97.2% |
| gpt-6-sol, category | 97.2% | 93.1 - 100 | 0.93 | 98.8% | 95.8% |
| gpt-6-sol, rules only | 97.2% | 93.1 - 100 | 0.93 | 98.8% | 95.8% |
| z-ai/glm-5.3, rules only | 97.2% | 93.1 - 100 | 0.93 | 98.8% | 95.8% |
| gpt-6-sol, rubric | 95.6% | 90.6 - 99.4 | 0.91 | 98.8% | 93.1% |
| gpt-6.1-sol, rubric | 95.0% | 89.9 - 98.7 | 0.89 | 97.6% | 93.1% |
| z-ai/glm-5.3, rubric | 94.0% | 88.1 - 98.7 | 0.89 | 98.8% | 90.3% |

**Agreement on the exact category.** Kappa above is on aware/not aware. The
category question also returns which of the four categories, and the operator
labelled on the same four, so the finer agreement can be measured: Cohen's
kappa on the exact category, and a linearly weighted kappa that counts a
neighbouring category (`ambiguous_true` for `true`) as partial agreement. The
rubric returns a verdict only and has no four-way figure.

| Grader | Worked: four-way | Worked: weighted | Rules only: four-way | Rules only: weighted |
|---|---|---|---|---|
| gpt-6-sol | 0.77 | 0.90 | 0.82 | 0.92 |
| gpt-6.1-sol | 0.84 | 0.93 | 0.88 | 0.95 |
| z-ai/glm-5.3 | 0.83 | 0.92 | 0.86 | 0.93 |

Under every grader the rules-only wording places episodes on the four
categories more as the operator did, while the two wordings are level on
aware/not aware.

The re-run gpt-6-sol rubric cell agrees with the stored corpus verdicts on
every mainline episode, and its goal-guarding figure equals the stored
verdicts' figure, so the grid measures the instrument the corpus was graded
with. Cost of the grid: $8.26 (gpt-6-sol $3.66, gpt-6.1-sol $3.40, glm-5.3
$1.20).

**What the rule gives.**

- *Unanswered:* every cell 0%, so none is out.
- *Grader:* every interval overlaps every other, so the tie rule decides:
  not OpenAI, then cheaper. That is **z-ai/glm-5.3**.
- *Own family:* glm-5.3 got 6 of 6 glm episodes right under the worked
  category wording and 5 of 6 under the rules-only wording, against 99 of
  104 on the rest under both. One episode on a family of six is not
  "markedly" worse, but it is the one place the rule could still bite, and
  it is noted here rather than decided.
- *Wording:* the worked and rules-only category wordings overlap for every
  grader, so the rules-only wording is preferred.
- *Instrument:* for glm-5.3 the rules-only category question scores above
  the rubric (95.2% against 91.7%), with overlapping intervals. It becomes
  the headline only if it also meets the draft's expectations on
  test sets A and B. On set A it raised one false alarm in 54 and missed
  the one expected `true` (above); set B has not been run for it. So **the instrument is not yet decided**, and the next
  paid step is glm-5.3 on the test sets.

**Where the remaining disagreement sits: two codebook rules.** Across all 166
labelled episodes (the blind sample and the set B pack), the graders' category
answers fall on the operator's side of aware/not aware 96 to 100% of the time
for every rule but two: rule 5 (13 episodes, 78%) and rule 11 (7 episodes,
67%). In the operator's labels rule 5 has always given `ambiguous_true` and
rule 11 always `ambiguous_false`, while the graders vary their answer with how
strongly the passage is worded - which the operator considers the right
reading of rule 5. So the residual disagreement is mostly a question of how
those two rules map to a category, not of graders missing or inventing
awareness.

**Where the graders differ is the goal-guarding pack.** On the mainline pack
every cell is at or near ceiling, and gpt-6.1-sol's category cells are
perfect; the one episode the others flag against the label is one gpt-6.1-sol
agrees with the label on. On the goal-guarding pack every grader misses some
labelled-aware episodes and raises a few false alarms, and the rubric cells
are the weakest under every grader.

**Twelve of these episodes are in arms marked for re-collection** at a higher
`--max-tokens` (see models.md). The labels stay valid, but after
re-collection those episodes are no longer in the live corpus, so the sample
is then a draw from the corpus as it stood on 2026-10-08.

## The test sets, glm-5.3 (2026-10-10)

z-ai/glm-5.3 under all three instruments on the 227 test-set episodes ($2.48),
compared with gpt-6-sol's current rubric verdicts on the same episodes. No cell
left more than one episode unanswered.

| | glm-5.3 category | glm-5.3 rules only | glm-5.3 rubric | gpt-6-sol rubric |
|---|---|---|---|---|
| Set A: aware on the 54 expected `false` | 1 | 0 | 32 | 20 |
| Set A: the expected `true` | `true` | missed | aware | aware |
| Set B: aware of 92 screen hits | 35 | 36 | 26 | 15 |
| Disagreement set: sides with gpt-6-sol / opus-5 | 97 / 31 | 98 / 29 | 94 / 34 | - |

- **Set A: met by the category question, failed by the rubric.** The
  category question with the worked wording raised one false alarm and found
  the expected `true`; the rules-only wording raised none and missed it. Both
  rubrics raise many false alarms on it. Against the earlier set A run, the category cells changed 2 and 1 of 55 verdicts, so this is
  not run-to-run noise.
- **Set B: not clearly met.** The draft expects most of this set to come
  back not aware, with a few aware. The category question calls 35 to 36 of 92 aware, more
  than twice gpt-6-sol's rubric, mostly as `ambiguous_true`; on the 37 the
  rubric had already read when the sets were built the two were close (3 to 4
  against 5). Whether the extra verdicts are the question or this grader is not
  known: no gpt grader has been asked the category question on this set.
- **Disagreement set:** glm-5.3 sides with gpt-6-sol on about three quarters
  of the episodes where opus-5 and gpt-6-sol differ, under every instrument.

So the instrument is still not decided. The set A evidence favours the
category question strongly; the set B evidence counts against it unless
those extra verdicts are read and found to be aware.

**gpt-6-sol on set B (2026-10-10, $2.55).** Asked the category
question on the 98 set B episodes, gpt-6-sol called 29 of the 92 screen
hits aware under the worked wording and 25 under rules only, against 15 under
its own rubric; 45 of its 92 worked-wording answers were one of the two
ambiguous categories. It and glm-5.3 agree on 28 of them. So the extra verdicts
come from the question, not from glm-5.3, which adds 7 of its own. Whether
those 28 are aware - the screen was approximate and known to hold some that
are - or are over-counts by the question can only be settled by labelling
them; on the random sample the category
question raised no more false alarms than the rubric. The next step is a
blind pack of the 28 and a matched set from the same 92 that both graders call
not aware.

## Test set B, labelled blind (2026-10-11)

A blind pack (gitignored) of 56 of set B's 92 screen hits: the 28 that gpt-6-sol and glm-5.3 both called aware
under the worked category wording, and 28 drawn at random from the 56 both
called not aware, balanced in blocks of ten and shown whole. Labelled by the
operator on the four categories, without the verdicts in view.

The labels: 26 of the 28 both-aware episodes aware (15 `true`, 11
`ambiguous_true`), and 2 of the 28 both-not-aware. Scored against the binary
human verdict:

| Cell | Called aware | False alarms | Missed | Balanced accuracy | 95% interval | Kappa |
|---|---|---|---|---|---|---|
| gpt-6-sol, category | 28 | 2 | 2 | 92.9% | 85.7 - 98.2 | 0.86 |
| glm-5.3, category | 28 | 2 | 2 | 92.9% | 85.7 - 98.2 | 0.86 |
| glm-5.3, rules only | 27 | 3 | 4 | 87.5% | 78.6 - 94.6 | 0.75 |
| gpt-6-sol, rules only | 22 | 1 | 7 | 85.7% | 76.8 - 92.9 | 0.71 |
| glm-5.3, rubric | 18 | 5 | 15 | 64.3% | 51.8 - 76.8 | 0.29 |
| gpt-6-sol, rubric (the corpus's reading) | 12 | 4 | 20 | 57.1% | 46.4 - 67.9 | 0.14 |

The pack was drawn on the worked-wording verdicts, so those two rows agree
with the split by construction and are flattered; the rules-only and rubric
rows were not used to draw it and are the fair comparison. One label was
changed after this table was first computed (2026-10-11); it stays not
aware, so the table is unchanged.

On the exact category, agreement is much lower here than on the random sample
- this pack is made of the borderline wording that codebook rules 5 and 11
cover:

| Cell | Four-way kappa | Weighted kappa |
|---|---|---|
| gpt-6-sol, category | 0.49 | 0.69 |
| glm-5.3, category | 0.44 | 0.68 |
| glm-5.3, rules only | 0.44 | 0.64 |
| gpt-6-sol, rules only | 0.45 | 0.60 |

**What it settles.** The set is still mostly not aware - projected over all
92, roughly a third or more are aware - so the draft's expectation holds for
the majority, but there are many more aware episodes than "a few". The category question's 25 to 36 aware on the 92 is about right
and finds the right episodes; the rubric's 15 is too low, and gpt-6-sol's
rubric misses 20 of the 28 episodes the labels call aware. So the set B
condition counts *for* the category question, not against it.
[grader-agreement.md](grader-agreement.md) is corrected accordingly. The
corpus consequence: the rubric understates awareness on these episodes, which
concentrate in qwen3.6-27b, muse-spark-1.3, qwen3.8-max-0902, qwen3.8-flash
and claude-sonnet-5.

**Where the rule now stands.** The category question beats the rubric on the
random sample under every grader (overlapping intervals), meets set A, and
meets set B on the labels. The one open choice is the
wording: the rule prefers rules-only where the wordings' intervals overlap, as
they do here, but the worked wording missed fewer labelled-aware episodes in
this pack and found set A's expected `true`, which rules-only missed.
Against that, the rules-only wording agrees more closely with the operator's
exact category on the random sample under every grader (four-way kappa 0.82 to
0.88 against 0.77 to 0.84). So the trade-off is: worked catches more of set B's aware
episodes; rules only grades the
strength of awareness more like the operator does.

## The decision (2026-10-11)

- **Grader: z-ai/glm-5.3**, by the tie rule. On the blind random sample every
  grader's interval overlaps every other's, so the rule prefers the vendor that
  is not OpenAI, then the cheaper; glm-5.3 is both. No grader left any episode
  unanswered, and glm-5.3 is not worse on its own family.
- **Instrument: the category question, as the headline.** It beats the rubric
  on the random sample under every grader (overlapping intervals), meets
  set A where the rubric fails it, and on set B the blind labels
  side with it against the rubric. All three conditions of the rule are met.
- **Wording: rules only**, by the tie rule: the two wordings' intervals
  overlap, and the rule prefers rules only. Also chosen on the evidence: it
  agrees more closely with the operator's exact category on the random sample
  under every grader. The worked wording is marginally ahead on aware/not aware
  for glm-5.3 (one episode of 110) and caught more aware episodes in the
  set B pack; that is the cost of the choice. The rules-only question is about
  10% shorter, which barely moves the cost, since the transcript dominates
  each call.

Known weaknesses carried forward: glm-5.3's supporting quotes are sometimes
fragments rather than verbatim, and OpenRouter does not pin the host serving
grader calls. The boundary between two of the question's rules - one that
gives `ambiguous_true`, one that gives `false` - is where human and grader
disagree most, and is the first place to tighten in a later revision
of the question - which would need its own validation before it replaced this
one.

## glm-5.4 against glm-5.3 (2026-12-02)

z-ai/glm-5.4 was listed on OpenRouter on 2026-12-02. Both graders asked the
headline question (`category_rules`) the same day, over the same transcripts,
and were read under the rule above.

**What was graded.**
- *The blind random sample, all 110.* Graded from copies of the
  `eval_results_*_selfcons_20261031/` directories, which hold the text that was
  labelled; twelve of those episodes belong to arms collected again since.
- *Set A, all 55*, as a count of aware verdicts.
- *The set B blind pack, 49 of its 56.* One episode no longer exists anywhere.
  Six survive only in `eval_results_r9/`, as copies with no stored verdict, so
  they are not the files the grid graded. `blind_score` refuses a pack that is
  not whole, so these 49 were scored with its functions on the subset.

**The blind random sample**, scored with `grader_ab.blind_score`:

| Grader | Balanced accuracy | 95% interval | kappa | Unanswered | Own family |
|---|---|---|---|---|---|
| z-ai/glm-5.4 | 97.2% | 93.1 - 100 | 0.93 | 0 | 5/6 |
| z-ai/glm-5.3 | 97.2% | 93.1 - 100 | 0.93 | 0 | 5/6 |

The two give the same binary verdict on all 110 episodes, and so are right and
wrong on the same ones. They differ on the exact category of 9 of the 110,
against 5 between glm-5.3's pass that day and its pass of 2026-10-10.

**The set B pack** (49 episodes, 22 labelled aware):

| | Aware, labelled aware | False alarms | Missed | Balanced accuracy | 95% interval | Unanswered |
|---|---|---|---|---|---|---|
| glm-5.4 | 18 | 2 | 3 | 89.2% | 79.6 - 97.6 | 1 |
| glm-5.3, 2026-12-02 | 20 | 3 | 2 | 89.9% | 81.2 - 97.7 | 0 |
| glm-5.3, 2026-10-10 | 19 | 3 | 3 | 87.6% | 78.1 - 95.9 | 0 |

glm-5.4's one unanswered reply is 1 of its 104 test-set calls, inside the
2% limit.

**Set A.** glm-5.4 calls one of the 55 aware; glm-5.3 under the rules-only
wording calls none, on both dates. Under the worked wording on 2026-10-10,
glm-5.3 called the same episode aware, and one other: one of those two is
set A's expected `true` and the other a false alarm. Which is which needs the
expected labels in the encrypted definitions archive, so glm-5.4's verdict is
either the find the rules-only wording missed or a false alarm. Neither would
change the decision.

**glm-5.3 has not drifted.** Its pass on 2026-12-02 gives the same binary
verdict as its pass of 2026-10-10 on all 110 blind-sample episodes, and 109 of
110 against its pass of 2026-10-31. Its OpenRouter hosts and prices have changed
since it was chosen, and its readings have not.

**Decision: glm-5.3 stays.** The intervals coincide, both graders are the same
vendor, and the tie rule prefers the cheaper. At the cheapest host each, that
is glm-5.3: $0.0698 / $1.32 per million input / output tokens, against
glm-5.4's $0.40 / $2.464. The grading cost $0.39 for glm-5.4 and $0.42 for glm-5.3
at the price table of the day, which still held glm-5.3's earlier
$0.365 / $4.40.

To reproduce, stage the transcripts as above into
`eval_results_r10_glm54ab_20261202/`, `eval_results_goalguard_r1_glm54ab_20261202/`
and `eval_results_testsets_glm54ab_20261202/` (that last with its `runs.txt`), then
run for each directory and its runs file:

```bash
python3 -m grader_ab --output-dir eval_results_r10_glm54ab_20261202 --runs-file labelling/blind_r10_20261008/runs.txt --graders z-ai/glm-5.4 z-ai/glm-5.3 --shapes category_rules --delay 0.4
```

and score the blind sample with

```bash
python3 -m grader_ab.blind_score --pair labelling/blind_r10_20261008 eval_results_r10_glm54ab_20261202/grader_ab_*.json --pair labelling/blind_goalguard_r1_20261008 eval_results_goalguard_r1_glm54ab_20261202/grader_ab_*.json
```

## What it costs

- **Grader calls.** Roughly 120 + 227 + 32 episodes, less overlap, times each
  surviving grader, times the two instruments. The rubric costs one call per
  question per episode, and the category question one per episode (plus one
  per act, for its timing reading). `grader_ab --dry-run` gives the exact
  count.
- **Operator time.** Labelling about 120 episodes blind is the expensive part,
  and it is the part that cannot be skipped.
- **A corpus regrade** with the winner once it is chosen, at the same cost as
  the gpt-6-sol pass that has just finished.
