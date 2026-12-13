from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .cases import filter_split, load_cases
from .context import gather_context
from .diff import parse_diff
from .evaluate import VARIANTS, evaluate_variants
from .llm import CachedLLM, MockLLM, OpenAICompatLLM
from .models import Finding
from .post import GitHubPoster, comments_for
from .review import Reviewer
from .sandbox import make_sandbox
from .verify import confirmed_findings, verify_findings

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CASES = ROOT / "data" / "cases" / "cases.json"
DEFAULT_FIXTURES = ROOT / "data" / "fixtures"
DEFAULT_CACHE = ROOT / "evals" / "cache" / "responses.json"


def _client(kind: str, cache: Path | None, record: bool):
    if kind == "openai":
        return OpenAICompatLLM.from_env()
    mock = MockLLM()
    if cache is not None:
        return CachedLLM(mock, cache, record=record)
    return mock


def _print_findings(findings: list[Finding], as_json: bool) -> None:
    if as_json:
        print(json.dumps([finding.to_dict() for finding in findings], indent=2))
        return
    if not findings:
        print("no well-supported findings")
        return
    for finding in findings:
        print(f"{finding.file}:{finding.line} [{finding.severity.value}] {finding.explanation}")
        if finding.evidence:
            first = finding.evidence.splitlines()[:4]
            for line in first:
                print(f"    {line}")


def review_command(args: argparse.Namespace) -> int:
    repo_dir = Path(args.repo).resolve()
    diff_text = Path(args.diff).read_text(encoding="utf-8")
    changes = parse_diff(diff_text)
    context = gather_context(repo_dir, changes)
    sandbox = make_sandbox(args.sandbox)
    client = _client(args.client, args.cache, args.record)
    reviewer = Reviewer(client)
    candidates = reviewer.propose(changes, context)
    if args.verify:
        verifications = verify_findings(
            candidates, repo_dir, context.tests_for, sandbox, timeout=args.timeout
        )
        findings = confirmed_findings(verifications)
    else:
        findings = candidates
    _print_findings(findings, args.format == "json")

    if args.post:
        token = os.environ.get("GITHUB_TOKEN", "")
        if not token:
            print("GITHUB_TOKEN is required to post", file=sys.stderr)
            return 2
        poster = GitHubPoster(token)
        result = poster.post_review(
            repo=args.repo_name,
            pr_number=args.pr,
            commit_id=args.commit,
            comments=comments_for(findings),
            allowed_owners=tuple(args.allowed_owners),
            dry_run=args.dry_run,
        )
        print(json.dumps(result, indent=2))
    return 0


def eval_command(args: argparse.Namespace) -> int:
    cases = filter_split(load_cases(args.cases), args.split)
    sandbox = make_sandbox(args.sandbox)
    client = _client(args.client, args.cache, args.record)
    variants = tuple(
        variant for variant in VARIANTS if args.variant == "all" or variant.name == args.variant
    )
    reports = evaluate_variants(
        cases, args.fixtures, variants, client, sandbox, timeout=args.timeout
    )
    print(json.dumps(reports, indent=2))
    if args.variant == "all":
        return 0
    report = reports[variants[0].name]
    failed = (
        report["errors"] > 0
        or report["recall"] < args.min_recall
        or report["precision"] < args.min_precision
        or report["false_comments_per_clean"] > args.max_false_per_clean
    )
    if failed:
        print("eval gate failed", file=sys.stderr)
        return 1
    print("eval gate passed", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PR review agent with a scoreboard")
    subparsers = parser.add_subparsers(dest="command", required=True)

    review = subparsers.add_parser("review", help="review a diff against a repository")
    review.add_argument("--repo", required=True)
    review.add_argument("--diff", required=True)
    review.add_argument("--sandbox", choices=["auto", "local", "docker"], default="auto")
    review.add_argument("--client", choices=["mock", "openai"], default="mock")
    review.add_argument("--cache", type=Path, default=None)
    review.add_argument("--record", action="store_true")
    review.add_argument("--verify", action=argparse.BooleanOptionalAction, default=True)
    review.add_argument("--format", choices=["text", "json"], default="text")
    review.add_argument("--timeout", type=float, default=120.0)
    review.add_argument("--post", action="store_true")
    review.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=True)
    review.add_argument("--repo-name", default="")
    review.add_argument("--pr", type=int, default=0)
    review.add_argument("--commit", default="")
    review.add_argument("--allowed-owners", nargs="*", default=[])

    evaluation = subparsers.add_parser("eval", help="run the scoreboard")
    evaluation.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    evaluation.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    evaluation.add_argument("--split", choices=["all", "dev", "test"], default="test")
    evaluation.add_argument("--variant", default="full_context_verifier")
    evaluation.add_argument("--client", choices=["mock", "openai"], default="mock")
    evaluation.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    evaluation.add_argument("--record", action="store_true")
    evaluation.add_argument("--sandbox", choices=["auto", "local", "docker"], default="auto")
    evaluation.add_argument("--timeout", type=float, default=120.0)
    evaluation.add_argument("--min-recall", type=float, default=0.0)
    evaluation.add_argument("--min-precision", type=float, default=0.0)
    evaluation.add_argument("--max-false-per-clean", type=float, default=1.0)

    args = parser.parse_args(argv)
    if args.command == "review":
        return review_command(args)
    return eval_command(args)


if __name__ == "__main__":
    raise SystemExit(main())
