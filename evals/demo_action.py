#!/usr/bin/env python3
"""Offline demo of the GitHub posting path.

Runs the pipeline on a fixture case, builds the review payload with a fake
GitHub transport, and prints exactly what would be posted. No network is used.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reviewer.cases import load_cases
from reviewer.evaluate import materialize, run_case, Variant
from reviewer.llm import MockLLM
from reviewer.post import GitHubPoster, comments_for
from reviewer.sandbox import make_sandbox


class DemoNamespace:
    """Stands in for a GitHub repository namespace owned by one login."""

    def __init__(self, login: str = "demo-owner") -> None:
        self.login = login
        self.calls: list[dict] = []

    def __call__(self, method, url, headers, payload):
        self.calls.append({"method": method, "url": url, "payload": payload})
        if url.endswith("/user"):
            return 200, {"login": self.login}
        if method == "GET" and "/repos/" in url:
            owner = url.split("/repos/", 1)[1].split("/", 1)[0]
            return 200, {"owner": {"login": owner}}
        if method == "POST":
            return 201, {"id": 1}
        return 404, {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo the GitHub review payload")
    parser.add_argument("--case", default=None)
    args = parser.parse_args()

    cases = load_cases(ROOT / "data" / "cases" / "cases.json")
    case = next((item for item in cases if item.id == args.case), None)
    if case is None:
        case = next(item for item in cases if item.is_bug and item.split == "dev")

    with tempfile.TemporaryDirectory(prefix="reviewer-demo-") as tmp:
        repo = materialize(case, ROOT / "data" / "fixtures", Path(tmp))
        run = run_case(
            case,
            repo,
            Variant("full_context_verifier", True, True),
            MockLLM(),
            make_sandbox("local"),
        )
    comments = comments_for(run.findings)

    transport = DemoNamespace()
    poster = GitHubPoster("demo-token", transport=transport)
    result = poster.post_review(
        "demo-owner/demo-repo",
        42,
        "demo-sha",
        comments,
        allowed_owners=("demo-owner",),
        dry_run=False,
    )
    print(
        json.dumps(
            {
                "case": case.id,
                "findings": [finding.to_dict() for finding in run.findings],
                "posted": result,
                "requests": transport.calls,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
