from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .models import Finding
from .sandbox import SandboxResult


@dataclass(frozen=True)
class Verification:
    finding: Finding
    status: str
    evidence: str
    tests_run: tuple[str, ...]

    @property
    def confirmed(self) -> bool:
        return self.status == "confirmed"


def test_command(test_file: str) -> list[str]:
    path = Path(test_file)
    directory = path.parent.as_posix() or "."
    return ["python3", "-m", "unittest", "discover", "-s", directory, "-p", path.name]


def verify_findings(
    findings: list[Finding],
    repo_dir: str | Path,
    tests_for: Callable[[str], tuple[str, ...]],
    sandbox,
    timeout: float = 120.0,
) -> list[Verification]:
    """Try to disprove each finding by running the related test files.

    A finding is confirmed only when a related test fails. Passing tests, or
    no related tests, mean the finding is rejected or unverified.
    """
    cache: dict[str, SandboxResult] = {}
    results: list[Verification] = []
    for finding in findings:
        tests = tests_for(finding.file)
        if not tests:
            results.append(
                Verification(finding, "unverified", "no related tests found", ())
            )
            continue
        ran: list[str] = []
        failure: SandboxResult | None = None
        for test_file in tests:
            if test_file not in cache:
                cache[test_file] = sandbox.run(
                    test_command(test_file), repo_dir, timeout=timeout
                )
            result = cache[test_file]
            ran.append(test_file)
            if not result.ok:
                failure = result
                break
        if failure is not None:
            results.append(
                Verification(
                    finding=finding,
                    status="confirmed",
                    evidence=f"{failure.command[0]} failed: {failure.output_tail()}",
                    tests_run=tuple(ran),
                )
            )
        else:
            results.append(
                Verification(
                    finding=finding,
                    status="rejected",
                    evidence="related tests passed",
                    tests_run=tuple(ran),
                )
            )
    return results


def confirmed_findings(verifications: list[Verification]) -> list[Finding]:
    confirmed: list[Finding] = []
    for verification in verifications:
        if verification.confirmed:
            finding = verification.finding
            confirmed.append(
                Finding(
                    file=finding.file,
                    line=finding.line,
                    severity=finding.severity,
                    explanation=finding.explanation,
                    evidence=verification.evidence,
                    rule=finding.rule,
                    verified=True,
                )
            )
    return confirmed
