from __future__ import annotations

import re

from .models import FileChange, Finding, Severity

_COMPARISON = re.compile(r"<=|>=|==|!=|<|>")
_ARITHMETIC = re.compile(r" // | \*\* | [+\-*/%] ")
_GUARD = re.compile(r"^\s*if\s+.+\bis\s+(not\s+)?None\b")
_SWALLOW = re.compile(r"^\s*except\b.*:\s*(pass|\.\.\.)\s*$")
_EXCEPT = re.compile(r"^\s*except\b")
_INDEX = re.compile(r"\[(-?\d+)\]")
_MINMAX = re.compile(r"\b(min|max)\(")


def _ops(pattern: re.Pattern[str], text: str) -> list[str]:
    cleaned = text.replace("->", " ")
    return pattern.findall(cleaned)


def _comparison_tokens(text: str) -> list[str]:
    return _ops(_COMPARISON, text)


def _arithmetic_tokens(text: str) -> list[str]:
    return [token.strip() for token in _ops(_ARITHMETIC, text)]


def _index_tokens(text: str) -> list[str]:
    return _INDEX.findall(text)


def _rule(removed: str, added: str, next_added: str | None) -> tuple[str, Severity, str] | None:
    if _SWALLOW.match(added) or (_EXCEPT.match(added) and next_added and next_added.strip() == "pass"):
        return ("exception", Severity.HIGH, "The change swallows an exception, hiding failures.")

    if any(_GUARD.match(line) for line in removed.splitlines()) and not any(
        _GUARD.match(line) for line in added.splitlines()
    ):
        return ("guard", Severity.HIGH, "A None guard was removed; callers may now hit an attribute error.")

    removed_cmp = _comparison_tokens(removed)
    added_cmp = _comparison_tokens(added)
    if added_cmp and removed_cmp and sorted(removed_cmp) != sorted(added_cmp):
        return (
            "boundary",
            Severity.MEDIUM,
            "A comparison operator changed; check the boundary condition and its tests.",
        )

    removed_bool = set(re.findall(r"\b(and|or)\b", removed))
    added_bool = set(re.findall(r"\b(and|or)\b", added))
    if removed_bool and added_bool and removed_bool != added_bool:
        return ("boolean", Severity.MEDIUM, "A boolean operator changed; the branch logic may be inverted.")

    removed_index = _index_tokens(removed)
    added_index = _index_tokens(added)
    if added_index and removed_index and removed_index != added_index:
        return ("index", Severity.MEDIUM, "An index literal changed; check the off-by-one case.")

    removed_minmax = _MINMAX.findall(removed)
    added_minmax = _MINMAX.findall(added)
    if added_minmax and removed_minmax and removed_minmax != added_minmax:
        return ("boundary", Severity.MEDIUM, "min/max was swapped; the result may pick the wrong element.")

    removed_math = _arithmetic_tokens(removed)
    added_math = _arithmetic_tokens(added)
    if added_math and removed_math and sorted(removed_math) != sorted(added_math):
        return ("arithmetic", Severity.LOW, "Arithmetic changed; verify the numeric result is still correct.")

    if re.match(r"^\s*return\b", removed) and re.match(r"^\s*return\b", added):
        removed_expr = removed.split("return", 1)[1].strip()
        added_expr = added.split("return", 1)[1].strip()
        if added_expr in {"None", "False", "0", "[]", "{}", '""', "''"} and removed_expr != added_expr:
            return ("return", Severity.MEDIUM, "The return value was replaced with a default; callers may break.")

    return None


def suspicion_findings(changes: tuple[FileChange, ...]) -> list[Finding]:
    """Deterministic heuristic reviewer used by the mock model and fallback."""
    findings: list[Finding] = []
    seen: set[tuple[str, int]] = set()
    for change in changes:
        for hunk in change.hunks:
            removed_lines = [line.text for line in hunk.removed]
            added = hunk.added
            for position, line in enumerate(added):
                if line.new_lineno is None:
                    continue
                next_added = added[position + 1].text if position + 1 < len(added) else None
                removed_text = "\n".join(removed_lines)
                match = _rule(removed_text, line.text, next_added)
                if match is None:
                    continue
                rule, severity, explanation = match
                key = (change.path, line.new_lineno)
                if key in seen:
                    continue
                seen.add(key)
                findings.append(
                    Finding(
                        file=change.path,
                        line=line.new_lineno,
                        severity=severity,
                        explanation=explanation,
                        evidence=f"changed line: {line.text.strip()}",
                        rule=rule,
                    )
                )
    return findings
