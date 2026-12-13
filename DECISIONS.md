# Decisions

## Global

- **Python 3.12 target, stdlib first.** The package has no runtime dependencies.
  `unittest` is used instead of `pytest` so the tests run on a bare interpreter.
  The optional model and GitHub adapters use `urllib`.
- **No database.** The spec does not require persistence, so no SQLite or
  PostgreSQL is used. Cases live in JSON and the response cache is one JSON file.
- **Offline by default.** `MockLLM` is a deterministic, clearly labelled stand-in
  that reads the diff from the prompt and applies fixed rules. A real
  OpenAI-compatible adapter is available through environment variables.
- **No Docker daemon in the build environment.** The sandbox prefers Docker when
  it is available and otherwise uses a Linux user+network namespace
  (`unshare --user --map-root-user --net`), which is verifiably offline here.

## Milestone 1: case builder

- **Mutation-based cases over hand-labelled diffs.** Fixture repositories are
  small MIT-licensed Python packages. The builder flips one AST node, keeps the
  mutation only when the suite passes before and fails after, and records the
  licence, deterministic base/head commit SHAs, diff and buggy function range.
- **Why mutation:** it guarantees "a test fails only with the bug" by
  construction, and it records a real bug type per operator.
- **Rejected:** downloading real repositories (no network, and unreviewable
  provenance); hand-writing 50 bugs (slow and easy to bias).
- **Clean changes are semantics-preserving refactors** (operand swaps and
  return-value extraction). Some of them still trip the reviewer heuristics,
  which is what makes the verifier measurable.
- **Split by repository**, 3 dev repositories and 2 held-out repositories.

## Milestone 2: baseline and scorer

- **Baseline is one prompt containing only the diff**, as the spec asks.
- **Response cache** is keyed by a hash of `CACHE_VERSION + prompt`, so changing
  prompts or the mock model invalidates old answers instead of silently reusing
  them.
- **Matching rule:** a finding matches a planted bug when it is in the expected
  file and inside the buggy function's line range. This is deliberately generous
  about the exact line and strict about the file and function.
- **Rejected:** exact-line matching (too brittle for a reviewer that comments on
  an adjacent line); fuzzy text matching (not reproducible).

## Milestone 3: context gathering

- Context is built with `ast`: changed functions, callers, and test files that
  reference the changed function names.
- **Measured result:** context does not change the deterministic mock's
  findings (same recall and precision), but it increases prompt size. It is used
  by the verifier to choose which tests to run. The ablation reports this
  honestly rather than claiming a quality gain that the numbers do not show.

## Milestone 4: verifier and sandbox

- **The verifier tries to disprove a finding by running related tests.** A
  finding is confirmed only on a test failure; passing tests reject it; no tests
  leaves it unverified and it is not posted.
- **Sandbox:** scrubbed environment allowlist, a temporary HOME, and a network
  namespace. Docker mode uses `--network none`. A probe test asserts that the
  sandbox cannot reach the network and that a parent `GITHUB_TOKEN` is invisible.
- **Rejected:** running generated tests on the host with the caller's
  environment (leaks secrets); a full container runtime (no daemon available).

## Milestone 5: GitHub Action

- Composite action plus a CLI `--post` path.
- **Ownership check:** posting is refused unless the repository owner is the
  authenticated login or is listed in `allowed-owners`.
- **Dry run by default.** The live posting path is exercised with an injected
  transport; it is not verified against a real repository in this environment.
  `evals/demo_action.py` prints the exact payload.

## Process note

The held-out split is never used to change the heuristic. Two boundary cases in
the held-out split are missed because the heuristic tracks comparison operators
but not membership flips (`in` -> `not in`). A fix was obvious, but it would have
been tuned on the test split, so it was not applied. It is listed as a next step.
