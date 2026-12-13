#!/usr/bin/env python3
"""Run the reviewer scoreboard and its CI gate.

Numbers printed here are the only numbers quoted in the README.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reviewer.cases import filter_split, load_cases
from reviewer.evaluate import VARIANTS, evaluate_variants
from reviewer.llm import CachedLLM, MockLLM, OpenAICompatLLM
from reviewer.sandbox import make_sandbox


def _client(args):
    if args.client == "openai":
        return OpenAICompatLLM.from_env()
    mock = MockLLM()
    if args.cache is not None:
        return CachedLLM(mock, args.cache, record=args.record)
    return mock


def main() -> int:
    parser = argparse.ArgumentParser(description="Reviewer scoreboard")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "cases" / "cases.json")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "data" / "fixtures")
    parser.add_argument("--split", choices=["all", "dev", "test"], default="test")
    parser.add_argument("--variant", default="full_context_verifier")
    parser.add_argument("--client", choices=["mock", "openai"], default="mock")
    parser.add_argument(
        "--cache", type=Path, default=ROOT / "evals" / "cache" / "responses.json"
    )
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--sandbox", choices=["auto", "local", "docker"], default="auto")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--min-recall", type=float, default=0.85)
    parser.add_argument("--min-precision", type=float, default=0.9)
    parser.add_argument("--max-false-per-clean", type=float, default=0.5)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    cases = filter_split(load_cases(args.cases), args.split)
    reports = evaluate_variants(
        cases, args.fixtures, VARIANTS, _client(args), make_sandbox(args.sandbox), timeout=args.timeout
    )

    header = f"{'variant':24} {'cases':>5} {'recall':>7} {'prec':>6} {'f/clean':>8} {'tests':>6} {'prompt_chars':>12}"
    print(f"split: {args.split} ({len(cases)} cases)")
    print(header)
    for name, report in reports.items():
        print(
            f"{name:24} {report['cases']:>5} {report['recall']:>7} "
            f"{report['precision']:>6} {report['false_comments_per_clean']:>8} "
            f"{report['tests_run']:>6} {report['prompt_chars']:>12}"
        )

    chosen = reports[args.variant]
    print(json.dumps(chosen, indent=2))
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")

    failed = (
        chosen["errors"] > 0
        or chosen["recall"] < args.min_recall
        or chosen["precision"] < args.min_precision
        or chosen["false_comments_per_clean"] > args.max_false_per_clean
    )
    if failed:
        print("eval gate failed", file=sys.stderr)
        return 1
    print("eval gate passed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
