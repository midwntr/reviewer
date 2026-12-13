from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .cases import Case
from .context import gather_context
from .diff import parse_diff
from .llm import LLMClient
from .models import Finding
from .review import Reviewer
from .verify import confirmed_findings, verify_findings


@dataclass(frozen=True)
class Variant:
    name: str
    use_context: bool
    use_verifier: bool
    related_tests_only: bool = True


VARIANTS: tuple[Variant, ...] = (
    Variant("baseline_diff_only", use_context=False, use_verifier=False),
    Variant("context_only", use_context=True, use_verifier=False),
    Variant("full_context_verifier", use_context=True, use_verifier=True),
    Variant(
        "verifier_all_tests", use_context=False, use_verifier=True, related_tests_only=False
    ),
)


@dataclass
class CaseRun:
    case_id: str
    variant: str
    candidates: list[Finding] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    prompts: int = 0
    prompt_chars: int = 0
    tests_run: int = 0
    duration_s: float = 0.0
    error: str = ""


def materialize(case: Case, fixtures_dir: Path, workdir: Path) -> Path:
    """Copy the fixture repository and apply the case diff at head."""
    source = fixtures_dir / case.fixture
    repo_dir = workdir / case.id
    if repo_dir.exists():
        def _onerror(func, target, _exc):
            os.chmod(target, 0o700)
            func(target)

        shutil.rmtree(repo_dir, onerror=_onerror, ignore_errors=True)
    shutil.copytree(source, repo_dir, dirs_exist_ok=True)
    git = ["git", "-c", "user.name=Reviewer", "-c", "user.email=reviewer@example.com"]
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(git + ["add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(git + ["commit", "-qm", "base"], cwd=repo_dir, check=True)
    patch = workdir / f"{case.id}.patch"
    patch.write_text(case.diff, encoding="utf-8")
    subprocess.run(
        ["git", "apply", "--whitespace=nowarn", str(patch)],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    return repo_dir


def run_case(
    case: Case,
    repo_dir: Path,
    variant: Variant,
    client: LLMClient,
    sandbox,
    timeout: float = 120.0,
) -> CaseRun:
    started = time.monotonic()
    run = CaseRun(case_id=case.id, variant=variant.name)
    try:
        changes = parse_diff(case.diff)
        context = gather_context(repo_dir, changes) if variant.use_context else None
        reviewer = Reviewer(client)
        candidates = reviewer.propose(changes, context)
        run.candidates = candidates
        run.prompts = reviewer.prompts
        run.prompt_chars = reviewer.prompt_chars
        if variant.use_verifier:
            if variant.related_tests_only and context is not None:
                tests_for = context.tests_for
            else:
                all_tests = tuple(
                    path.relative_to(repo_dir).as_posix()
                    for path in sorted((repo_dir / "tests").glob("test_*.py"))
                )
                tests_for = lambda _file: all_tests  # noqa: E731
            verifications = verify_findings(
                candidates, repo_dir, tests_for, sandbox, timeout=timeout
            )
            run.findings = confirmed_findings(verifications)
            run.tests_run = sum(len(item.tests_run) for item in verifications)
        else:
            run.findings = candidates
    except Exception as exc:  # keep one bad case from aborting the suite
        run.error = f"{type(exc).__name__}: {exc}"
    run.duration_s = time.monotonic() - started
    return run


def _matches(finding: Finding, case: Case) -> bool:
    return case.contains_line(finding.file, finding.line)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def score(cases: list[Case], runs: list[CaseRun]) -> dict:
    by_id = {run.case_id: run for run in runs}
    bug_cases = [case for case in cases if case.is_bug]
    clean_cases = [case for case in cases if not case.is_bug]

    tp = 0
    fp = 0
    total_findings = 0
    matched_bugs = 0
    candidate_matched = 0
    by_type: dict[str, list[int]] = {}
    clean_comments = 0
    errors = 0

    for case in cases:
        run = by_id.get(case.id)
        if run is None:
            continue
        if run.error:
            errors += 1
        matched = False
        for finding in run.findings:
            total_findings += 1
            if case.is_bug and _matches(finding, case):
                tp += 1
                matched = True
            else:
                fp += 1
        if case.is_bug:
            matched_bugs += int(matched)
            bucket = by_type.setdefault(case.bug_type, [0, 0])
            bucket[1] += 1
            bucket[0] += int(matched)
            if any(_matches(finding, case) for finding in run.candidates):
                candidate_matched += 1
        else:
            clean_comments += len(run.findings)

    return {
        "cases": len(cases),
        "bug_cases": len(bug_cases),
        "clean_cases": len(clean_cases),
        "errors": errors,
        "candidate_recall": round(candidate_matched / len(bug_cases), 4) if bug_cases else 0.0,
        "recall": round(matched_bugs / len(bug_cases), 4) if bug_cases else 0.0,
        "precision": round(tp / total_findings, 4) if total_findings else 0.0,
        "findings": total_findings,
        "true_positives": tp,
        "false_positives": fp,
        "false_comments_per_clean": round(clean_comments / len(clean_cases), 4)
        if clean_cases
        else 0.0,
        "recall_by_type": {
            name: round(hits / total, 4) for name, (hits, total) in sorted(by_type.items())
        },
        "llm_calls": sum(run.prompts for run in runs),
        "prompt_chars": sum(run.prompt_chars for run in runs),
        "tests_run": sum(run.tests_run for run in runs),
        "duration_s": round(sum(run.duration_s for run in runs), 3),
    }


def evaluate_variants(
    cases: list[Case],
    fixtures_dir: str | Path,
    variants: tuple[Variant, ...],
    client: LLMClient,
    sandbox,
    timeout: float = 120.0,
) -> dict[str, dict]:
    reports: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="reviewer-eval-", ignore_cleanup_errors=True) as tmp:
        workdir = Path(tmp)
        for case in cases:
            repo_dir = materialize(case, Path(fixtures_dir), workdir)
            for variant in variants:
                run = run_case(case, repo_dir, variant, client, sandbox, timeout)
                reports.setdefault(variant.name, {"runs": []})["runs"].append(run)
    return {
        name: score(cases, payload["runs"]) for name, payload in reports.items()
    }


def stable_report(report: dict) -> dict:
    """Drop timing so reports can be compared across runs."""
    return {key: value for key, value in report.items() if key != "duration_s"}
