from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class HunkLine:
    kind: str
    text: str
    old_lineno: int | None
    new_lineno: int | None


@dataclass(frozen=True)
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    lines: tuple[HunkLine, ...]

    @property
    def removed(self) -> tuple[HunkLine, ...]:
        return tuple(line for line in self.lines if line.kind == "-")

    @property
    def added(self) -> tuple[HunkLine, ...]:
        return tuple(line for line in self.lines if line.kind == "+")


@dataclass(frozen=True)
class FileChange:
    path: str
    old_path: str | None
    hunks: tuple[Hunk, ...]

    @property
    def added_lines(self) -> tuple[HunkLine, ...]:
        return tuple(line for hunk in self.hunks for line in hunk.added)

    @property
    def removed_lines(self) -> tuple[HunkLine, ...]:
        return tuple(line for hunk in self.hunks for line in hunk.removed)


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    severity: Severity
    explanation: str
    evidence: str = ""
    rule: str = ""
    verified: bool = False

    def to_dict(self) -> dict:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data


@dataclass(frozen=True)
class ChangedFunction:
    file: str
    name: str
    qualname: str
    start_line: int
    end_line: int
    is_async: bool = False

    def contains(self, line: int) -> bool:
        return self.start_line <= line <= self.end_line


@dataclass(frozen=True)
class Context:
    changed_functions: tuple[ChangedFunction, ...] = ()
    callers: tuple[tuple[str, tuple[str, ...]], ...] = ()
    related_tests: tuple[tuple[str, tuple[str, ...]], ...] = ()
    changed_file: str = ""

    def _lookup(self, pairs: tuple[tuple[str, tuple[str, ...]], ...], key: str) -> tuple[str, ...]:
        for name, values in pairs:
            if name == key:
                return values
        return ()

    def callers_for(self, function: str) -> tuple[str, ...]:
        return self._lookup(self.callers, function)

    def tests_for(self, file: str) -> tuple[str, ...]:
        return self._lookup(self.related_tests, file)

    def function_names(self) -> tuple[str, ...]:
        return tuple(function.name for function in self.changed_functions)
