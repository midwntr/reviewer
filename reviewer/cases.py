from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    id: str
    repo: str
    repo_license: str
    base_commit: str
    head_commit: str
    split: str
    label: str
    bug_type: str
    diff: str
    changed_files: tuple[str, ...]
    expected_file: str
    expected_start: int
    expected_end: int
    test_command: str
    fixture: str

    @property
    def is_bug(self) -> bool:
        return self.label == "bug"

    def contains_line(self, file: str, line: int) -> bool:
        return file == self.expected_file and self.expected_start <= line <= self.expected_end


def load_cases(path: str | Path) -> list[Case]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Case(
            id=item["id"],
            repo=item["repo"],
            repo_license=item["repo_license"],
            base_commit=item["base_commit"],
            head_commit=item["head_commit"],
            split=item["split"],
            label=item["label"],
            bug_type=item["bug_type"],
            diff=item["diff"],
            changed_files=tuple(item["changed_files"]),
            expected_file=item["expected_file"],
            expected_start=int(item["expected_start"]),
            expected_end=int(item["expected_end"]),
            test_command=item["test_command"],
            fixture=item["fixture"],
        )
        for item in raw
    ]


def filter_split(cases: list[Case], split: str) -> list[Case]:
    if split == "all":
        return cases
    return [case for case in cases if case.split == split]
