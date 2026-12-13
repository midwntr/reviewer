#!/usr/bin/env python3
"""Check the milestone-1 invariant for every case.

For each bug case the repository suite must pass at the base commit and fail at
the head commit. For each clean case it must pass at both.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reviewer.cases import load_cases
from reviewer.evaluate import materialize
from reviewer.sandbox import LocalSandbox


def run_suite(repo: Path, command: str) -> int:
    return subprocess.run(
        command.split(), cwd=repo, capture_output=True, text=True, timeout=180
    ).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify case labels against the fixture suites")
    parser.add_argument("--cases", type=Path, default=ROOT / "data" / "cases" / "cases.json")
    parser.add_argument("--fixtures", type=Path, default=ROOT / "data" / "fixtures")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    failures: list[str] = []
    base_cache: dict[str, int] = {}
    with tempfile.TemporaryDirectory(prefix="reviewer-verify-") as tmp:
        workdir = Path(tmp)
        for case in cases:
            if case.fixture not in base_cache:
                base = workdir / f"base-{case.fixture}"
                shutil.copytree(args.fixtures / case.fixture, base)
                base_cache[case.fixture] = run_suite(base, case.test_command)
            if base_cache[case.fixture] != 0:
                failures.append(f"{case.id}: base suite does not pass")
                continue
            repo = materialize(case, args.fixtures, workdir)
            code = run_suite(repo, case.test_command)
            expected_fail = case.is_bug
            if expected_fail and code == 0:
                failures.append(f"{case.id}: bug case suite passes at head")
            if not expected_fail and code != 0:
                failures.append(f"{case.id}: clean case suite fails at head")

    print(f"checked {len(cases)} cases: {len(cases) - len(failures)} ok, {len(failures)} failed")
    for failure in failures:
        print(f"  {failure}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
