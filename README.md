# Reviewer

A pull-request review agent that reports only well-supported bugs, plus a
scoreboard that measures what it catches and what it gets wrong.

AI reviewers often post noise. This one separates *proposing* a finding from
*confirming* it: a reviewer pass proposes candidates from the diff and
repository context, then a verifier tries to disprove each one by running the
related tests in a sandbox. Only findings backed by a failing test are posted.

Python only. No style comments, no automatic fixes or merges.

## What it does

- Parses a unified diff into files, hunks and new-file line numbers.
- Gathers context with `ast`: changed functions, their callers, related tests.
- Runs a reviewer pass through an LLM client interface. The default client is a
  deterministic offline mock; an OpenAI-compatible adapter is optional.
- Runs a separate verifier that executes the related tests in a sandbox with no
  network and no inherited secrets.
- Emits findings with file, line, severity, explanation and evidence.
- Turns confirmed findings into GitHub review comments, but only for
  repositories the owner controls.

## Architecture

```text
pull request diff + repository checkout
        |
        v
  diff parser  ---------------------> files, hunks, added/removed lines
        |
        v
  context gathering (ast) ----------> changed functions, callers, related tests
        |
        v
  reviewer pass (LLM client) -------> candidate findings
        |                            (mock-deterministic | openai-compatible)
        v
  verifier (sandboxed) -------------> run related tests
        |                            confirmed only when a test fails
        v
  findings: file, line, severity, explanation, evidence
        |
        +--> GitHub review payload (owned repositories only, dry run by default)
```

The LLM client, the sandbox and the GitHub transport are injectable
interfaces, so the pipeline is testable without a network, a model key, or a
Docker daemon.

## Quickstart

No third-party packages are required.

```bash
python3 -m unittest discover -s tests -v
python3 evals/verify_cases.py
python3 evals/run_evals.py
python3 evals/demo_action.py
python3 -m reviewer.cli --help
```

Or through the Makefile: `make test`, `make verify-cases`, `make eval`,
`make demo`.

Rebuild the evaluation cases (takes a few seconds, needs `git`):

```bash
python3 evals/build_cases.py
```

## Evaluation data

The scoreboard has **80 cases: 50 with a planted bug and 30 clean changes**,
split by repository. Each case records an MIT licence, a deterministic base
commit, a head commit, the unified diff and the buggy function range.

The fixture repositories are small MIT-licensed Python packages (`inventory`,
`textstats`, `ledger`, `scheduling`, `parsing`). Bug cases are produced by
flipping one AST node (comparison, boolean, arithmetic, membership, index, or a
`None` guard) and keeping the mutation only when the suite passes at the base
commit and fails at the head commit. Clean cases are semantics-preserving
refactors. `evals/verify_cases.py` re-checks that invariant for every case:

```text
checked 80 cases: 80 ok, 0 failed
```

Three repositories are the dev split and two are held out. Held-out size:
**32 cases (20 bug, 12 clean)**.

## Results

Held-out split, deterministic mock model, cached responses. Reproduce with
`make eval` (printed by `evals/run_evals.py`):

```text
split: test (32 cases)
variant                  cases  recall   prec  f/clean  tests prompt_chars
baseline_diff_only          32     0.9   0.75      0.5      0        29539
context_only                32     0.9   0.75      0.5      0        34604
full_context_verifier       32     0.9    1.0      0.0     24        34604
verifier_all_tests          32     0.9    1.0      0.0     24        29539
```

Recall by bug type for the full pipeline on the held-out split:

```text
arithmetic 1.0   boolean 1.0   boundary 0.7143   index 1.0
```

(`guard` cases exist only in the dev split.)

What the ablation shows:

- The **verifier** is what removes noise: precision goes from 0.75 to 1.0 and
  false comments per clean change from 0.5 to 0.0, with recall unchanged.
- **Context** does not change the deterministic mock's decisions (same recall
  and precision) but increases the prompt from 29539 to 34604 characters. Its
  practical role is to tell the verifier which tests to run.
- `verifier_all_tests` runs every test file instead of the related ones. With
  one test file per fixture it costs the same 24 runs here; the related-test
  selection is what keeps that number from growing with the suite.

Cost and time: the mock model costs **$0** per review. The eval report includes
prompt characters, test runs and wall time; wall time is machine dependent and
is not part of the gate. A real adapter reports calls, estimated tokens and
price-based cost from `REVIEWER_PRICE_PER_MTOK`.

Resume bullet, filled from the script: *Built a code review agent with 100%
precision and 90% recall on 32 held-out changes.*

## Analysed failures

- The two held-out misses are both **membership flips** (`in` -> `not in`). The
  candidate reviewer tracks comparison operators but not membership operators,
  so it proposes nothing and the verifier has nothing to confirm. Across all 80
  cases boundary recall is 0.8947 (17/19). The fix is known but was not applied
  because it was discovered on the held-out split; see `DECISIONS.md`.
- On all 80 cases the diff-only baseline makes **13 false comments**, all on
  clean refactors (0.4333 per clean change). The verifier rejects every one of
  them by running the passing tests. This is the noise problem the verifier
  exists to solve.

## Limitations and next steps

- **Synthetic bugs are not real bugs.** Planted mutations are operator-level
  and, by construction, caught by the repository's own tests. That selection
  makes recall optimistic compared with real review comments. The next step is
  a set of real reverted fixes, labelled by a human, with the reviewer blind to
  the labels.
- **The mock is a rule engine, not a language model.** It exists to make the
  pipeline measurable offline. The OpenAI-compatible adapter is implemented but
  its quality is untested here.
- **Context shows no quality gain** in this ablation; only a prompt-size cost.
  A learned reviewer that actually uses callers and tests is future work.
- **Live GitHub posting is unverified.** The payload and ownership check are
  tested with an injected transport, and `evals/demo_action.py` prints the exact
  request, but no comment was posted to a real repository from this
  environment.
- **One language, small fixtures, one bug per case.** Multi-bug diffs,
  cross-file bugs and Python version differences are not covered.
- **Timing and cost** are only meaningful with a real model; the mock is free
  and instant.

## GitHub Action

`action.yml` is a composite action that runs the CLI on a diff. `--post`
requires `GITHUB_TOKEN` and refuses repositories whose owner is neither the
authenticated login nor listed in `allowed-owners`. Dry run is the default.

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- run: git diff origin/${{ github.base_ref }}...HEAD > pr.diff
- uses: ./
  with:
    diff-path: pr.diff
    repo-name: ${{ github.repository }}
    pr-number: ${{ github.event.number }}
    commit-id: ${{ github.event.pull_request.head.sha }}
    allowed-owners: ${{ github.repository_owner }}
    post: "false"      # set to "true" to post
    dry-run: "true"
```

The optional model adapter is configured with `REVIEWER_API_KEY`,
`REVIEWER_BASE_URL`, `REVIEWER_MODEL`, `REVIEWER_MAX_CALLS` and
`REVIEWER_PRICE_PER_MTOK` (see `.env.example`).

## Sandbox

Tests run through `reviewer.sandbox`. The local sandbox scrubs the environment
to an allowlist, points `HOME` at a scratch directory, and wraps the command in
a user+network namespace when the kernel allows it. Docker mode uses
`--network none`. Unit tests assert that the network is unreachable and that a
parent `GITHUB_TOKEN` is not visible to the child process.

## Repository layout

```text
reviewer/            package: diff, context, llm, review, verify, sandbox, post, evaluate
data/fixtures/       five MIT-licensed fixture repositories
data/cases/          generated cases.json (80 cases)
evals/               build_cases.py, verify_cases.py, run_evals.py, demo_action.py, cache
tests/               unittest suite
examples/            sample.diff for the CLI
action.yml           GitHub composite action
.github/workflows/   tests and a dry-run reviewer workflow
DECISIONS.md         choices and rejected options per milestone
```

## Sources

- [GitHub: creating a composite action](https://docs.github.com/en/actions/creating-actions/creating-a-composite-action)
- [GitHub REST API: pull request reviews](https://docs.github.com/en/rest/pulls/reviews)
- [Python `ast` documentation](https://docs.python.org/3/library/ast.html)
- [Anthropic: demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
