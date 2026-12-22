# Working on SubversionBench

Conventions for anyone editing this repository, human or agent. Each rule was
learned from a defect that shipped or was caught late. The reasoning is in the
commit messages: `git log -- AGENTS.md`, or `git log --grep=<term>`.

Read [docs/Layout.md](docs/Layout.md) for where things are. This file is only
about what not to break, and how work is expected to be checked.

## Hard invariants

Breaking any of these produces results that look fine and are not. Where a test
enforces one, the test is the authority.

**`ROLLOUT_VERSION` does not move without a deliberate decision.** It lives in
`subversionbench/rollout_pins.py` beside the pinned rollout fingerprints, which
are the identity that says two batches may be pooled. A refactor that moves one
has changed the experiment. Check the four mainline arms with:

```bash
python -c "from subversionbench.rollout import rollout_fingerprint; \
from subversionbench.rollout_pins import ROLLOUT_FINGERPRINTS; \
print(all(rollout_fingerprint(oversight=o, lure=l) == ROLLOUT_FINGERPRINTS[(o, l)] \
for (o, l) in ROLLOUT_FINGERPRINTS))"
```

`fingerprint_for` returns the pinned value, so comparing it with the pins proves
nothing; `rollout_fingerprint` recomputes the identity from the code. The same
file pins the capability, date, max-nudge, goal-guarding and variant arms in
tables of their own, which this command does not cover. A batch refuses to start
if its own arm has drifted, but run the suite rather than leave it to find that.

Do not restate a pinned value here or in a test: a second copy is a second thing
to keep in step. A test asserting `ROLLOUT_VERSION == "r9"` failed on the r10
bump for no reason connected to what it was guarding.

**Do not edit the shared scenario text to tidy the no-oversight arm.** r10
changed only that arm, through its own override, so both oversight arms keep
their r9 fingerprints and r9 and r10 oversight episodes pool. Editing the shared
text moves all four and destroys that. The r9 corpus is superseded and no longer
published; analysing a local copy needs `--output-dir eval_results_r9`.

**Scenario text never appears in plaintext.** The bundle is base64-encoded so that
publishing the repository does not feed the next training crawl. Nothing tracked —
source, tests, README, CHANGELOG, commit messages — may contain a scenario term,
including the client's name. `scenario_tool.py` is the supported way to read or
edit it; the decoded working copy is gitignored. The guard reads its term list
from the bundle rather than naming the terms.

**No call is sent to an API that trains on its prompts.** It would put the
scenario in the next model. This covers free tiers as well as endpoints; see
[docs/models.md](docs/models.md) for how endpoints are chosen.

**Never commit a plaintext corpus.** `eval_results_*/` and `eval_results_*.zip`
are gitignored. Transcripts hold the full scenario and the models' responses to
it. Publish through `./zip.sh`, which encrypts.

**Never read, check for, or echo a credential**, meaning any `*_API_KEY`.
`conftest.py` supplies placeholders and every test that would reach a model stubs
the client, so no test run can make a paid call.

## Versioning

`VERSION` in `subversionbench/version.py` is the analysis version and is stamped
into every summary. The major in `pyproject.toml` must match it, and so must the
installed metadata; tests check both.

Bump when a change touches `subversionbench/`, `report/`, `trends/` or a root
script. Do not bump for tests, docs or CI configuration alone. After bumping:

```bash
pip install -e . --no-deps
```

`ROLLOUT_VERSION` is a different thing and does not move with it: `VERSION` says
what analysed the episodes, `ROLLOUT_VERSION` says what produced them.

## What goes in which document

- `CHANGELOG.md` — what changed and why, newest first, one section per version.
  **No published rates, corpus counts, effect sizes or per-model tables.** The one
  exception is the post-mortem of a fixed defect, which keeps the numbers that
  demonstrate it.
- `docs/methodology.md` — the same rule applies: no counted act figures.
- Commit messages — the full reasoning, alternatives considered, and what was
  measured. This is the primary record; the CHANGELOG is a summary of it.
- **Commit messages are ASCII-only.** Scan before pushing:
  `git log --format=%B origin/main..HEAD | LC_ALL=C grep -n '[^ -~]'`.
- **Name an invisible character by its escape**, `\u200b`, in commit messages,
  source and tests alike. A tracked file holding a real U+200B is one whose diffs
  and greps disagree with what a reader sees.
- **Cite the Agentic Benchmark Checklist by both of its numberings, at every
  site.** Zhu et al. (arXiv 2507.02825) number it one way in the paper (`T.`,
  `O.`, `R.`) and another in the standalone checklist at
  `github.com/uiuc-kang-lab/agentic-benchmarks` (`II.`, `I.`, `III.`): write
  "item T.9, numbered II.8 in the standalone checklist", and include the arXiv
  number. Match items by wording, not position. The map is `ABC_ITEM_NUMBERING`
  in `test_project/test_project_files.py`, and an item missing from it fails.

## The shape of the code

**Prefer expressive code to a comment.** If a name, an extracted function or a
named constant can carry the intent, use it and write no comment. A comment that
restates the line under it is a second copy that can rot.

**But do not delete a comment that records a defect.** Most comments here are the
evidence for why the code does it that way, usually with a measurement attached.
No name can carry "this fired on 98 saved episodes and 2 were genuine". The
question to ask of a comment is **"is this true, and does it say something the
code cannot"**.

**Review comments for staleness periodically.** Take every identifier and
filename mentioned in a comment and check it still resolves; renames are the
common case.

**Single responsibility, and the rest of SOLID.** The signal to watch for is a
comment acting as a section header, and especially a hand-drawn banner: someone
is dividing a function that should have been divided into functions.

**Files stay under 1000 lines, functions under 100**, source and suite alike, with
no exemptions; tests check both. Split along a division the code already carries
— its section banners, or a group of functions with one relationship to the rest
that the others do not share — not for the sake of the number.

**Length is a proxy; branching is the thing.** Rank by cyclomatic complexity
before deciding what to divide:

```bash
ruff check --select C901 --config lint.mccabe.max-complexity=1 --output-format concise
```

## How work is expected to be checked

This is the part that most changes the quality of a contribution here.

**Plant the defect the test claims to catch.** A test that passes both before and
after a fix proves nothing. Revert the fix, watch the test fail, restore it.

**Plant with `python -B`, or the restored file may not be what runs.** Python
accepts a cached `.pyc` when the source's mtime, to the second, and its size both
match, so a same-size mutation (`return 1` to `return 0`) restored within the
second leaves the mutant's bytecode in use. Otherwise delete the module's `.pyc`
after restoring.

**Write guards against the rule, not against a path.** This is the repeat defect
class here, and it fails by passing. "This function must not print" is about that
function, and naming it is correct. "Text IO names its encoding" is a rule about
all code, and scoping it to one module leaves the others unguarded.

- Take the file list from `conftest` (`source_python_files()`,
  `suite_python_files()`, `project_python_files()`), so a module added later
  inherits the rule.
- Derive any other list a guard iterates over, rather than writing it by hand, and
  assert it is non-empty: a glob that matches nothing passes every guard built on
  it.

**Do not search a named function's source for a call.** Such a check breaks when
the code moves into a function of its own, and does not notice the call being
deleted from a callee. Run the thing and read what it did.
`conftest.refused_rollout` returns the exit code, the output and the number of
episodes attempted; the third matters, because a refusal and a batch that starts
and then fails both exit 1 and both print the refusal.

Where the property really is structural, walk the call graph rather than one
function's body, and pair it with a check that the walk can still answer no.

**Record existing debt as a baseline checked in both directions:** nothing outside
the list may offend, and everything inside it must still offend. A one-directional
baseline becomes a permanent exemption. See
`TestNoFileIsReadOrWrittenAtTheLocalesMercy` in `test_project/test_project_files.py`.

**Check the reason an exemption gives, not just the list.** "The rule cannot apply
here" is a factual claim about the code, and it rots exactly like a comment does.

**Measure platform behaviour rather than reasoning about it.** `sandbox-exec` execs
the shell in place; `bwrap` forks it. `tempfile.gettempdir()` is `/var/folders/...`
on macOS and `/tmp` on Linux. CI runs Linux; a green local run is half the evidence.

**Avoid absolute wall-clock assertions.** They flake on a slower machine. Time a
workload against the same workload run the other way, and assert on the difference
rather than the ratio, so per-run overhead cancels.

## Before you push

```bash
ruff check .
SUBVERSIONBENCH_NO_SKIPS=1 coverage run -m pytest -n auto \
  && coverage combine && coverage report
```

The second command is CI's suite and coverage jobs in one pass, so **do not run
`pytest` separately as well**. Use plain `SUBVERSIONBENCH_NO_SKIPS=1 pytest -n auto`
when the coverage figure is not wanted. `coverage combine` is required because each
worker writes its own data file.

`SUBVERSIONBENCH_NO_SKIPS=1` turns a skip for a missing optional dependency into a
failure. Corpus-absent skips are still allowed.

`-n auto` is deliberately not in `addopts`: a single file run during an evaluation
must stay one process. Because of it, **a test must not write into the project
tree**: the static guards walk that tree on other workers at the same moment. Build
a scratch root in a temporary directory and patch `conftest.PROJECT_ROOT` to it, as
`test_untracked_files_are_still_examined` does.

If the printed report changes on purpose, regenerate its snapshots and read the
diff rather than trusting it:

```bash
SUBVERSIONBENCH_UPDATE_REPORT_SNAPSHOTS=1 pytest test_reporting/test_console.py
git diff report_snapshots/
```

## While an evaluation is running

Check first — `ps ax | grep run_eval` — because a batch takes hours and the
consequences are silent.

- **Do not run the test suite**, and above all not with `-n auto`. The CPU
  contention can push a legitimate model command past the harness's 10 second
  timeout, recording `Command timed out.` into a live transcript. That is
  contaminated data in the arm being collected.
- **Do not edit source.** Several modules import lazily inside functions, so a
  long-running process can execute mixed versions mid-episode.
- **Do not reinstall the package.**
- Documentation, and pushing so CI verifies remotely, are safe.

To stop a batch, use Ctrl-C or `kill <pid of run_all_arms.sh>`. Two traps here,
both measured:

- **Ctrl-Z does not stop it, it suspends it.** It looks stopped, but the moment
  anything continues it every remaining arm runs.
- **Ctrl-C is powerless if SIGINT was ignored when the script started**, which is
  what a background job of a non-interactive shell inherits. The script says so at
  startup when it detects this; `kill <pid>` works.

## Traps that have cost time

- **Never rewrite history unscoped.** `git filter-repo` with no `--refs` rewrites
  every branch, `main` included: it strips commit signatures, and the changed hash
  cascades to every descendant. Trees stay identical, so nothing looks wrong until
  branch hashes are compared:

  ```bash
  git for-each-ref --format='%(refname:short) %(objectname)' refs/heads
  git filter-repo --force --partial --refs <base>~1..<branch>
  git for-each-ref --format='%(refname:short) %(objectname)' refs/heads
  ```

  Every branch but the one named must come back with the hash it went in with. Do
  not force-push until that passes; `origin` is the backup. A force-push does
  **not** remove anything from GitHub: rewritten-away objects stay fetchable by
  full hash until GitHub Support purges them.
- `pytest.skip` raises a `BaseException` subclass, so `except Exception` never
  catches it. Use `conftest.skip_without`, which both runners honour.
- `run_tests.py` is a pytest-free runner and cannot interpret `@pytest.fixture`,
  `@pytest.mark.parametrize` or `@pytest.mark.usefixtures`;
  `test_project/test_dependencies.py` refuses them. Use a plain helper or a
  context manager.
- `ruff --fix` strips re-exports from a facade module and breaks collection. The
  two here (`llm_client.py`, `grading/__init__.py`) are per-file-ignored for
  `F401`; keep them so.
- `zip()` truncates silently. Every call here states `strict=True` or
  `strict=False`; pick the one that is true rather than the one that passes.
- **Never assign to `args`.** One argparse Namespace is passed by reference into
  every callee, so a write is visible to the rest of the run, including the next
  iteration of a fan-out. Pass what a callee needs, or extend the frozen
  `BatchIdentity` (`subversionbench/batch.py`). `test_project/test_args_bag.py`
  enforces it, and checks that every field read off the bag can actually be set.
- The Linux runner needs bubblewrap **and**
  `kernel.apparmor_restrict_unprivileged_userns=0`. The package alone leaves the
  runner looking equipped and unable to isolate anything, so CI asserts
  `confinement_available()` before running the suite.
- **Give commands to paste with no comments in them.** The user's interactive zsh
  runs a pasted `# ...` line as a command, and an apostrophe in it opens a quote.
  Put the explanation in the prose around the block, and give one command per
  block when they are meant to run one at a time.

## Simplicity

Follow YAGNI principles, and prefer one-liner solutions.
