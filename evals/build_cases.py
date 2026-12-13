#!/usr/bin/env python3
"""Build the evaluation cases from the fixture repositories.

Bug cases are produced by mutating one AST node and keeping the mutation only
when the repository test suite passes on the base commit and fails on the
mutant. Clean cases are semantics-preserving refactors that keep the suite
green. Every case records its licence, base/head commit, diff and the function
range the bug lives in.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "data" / "fixtures"
OUTPUT = ROOT / "data" / "cases" / "cases.json"
TEST_COMMAND = "python3 -m unittest discover -s tests -v"

REPO_SPLIT = {
    "inventory": "dev",
    "textstats": "dev",
    "ledger": "dev",
    "scheduling": "test",
    "parsing": "test",
}

BUGS_PER_REPO = 10
CLEAN_PER_REPO = 6

COMPARE_FLIP = {
    ast.Lt: (ast.LtE, "boundary"),
    ast.LtE: (ast.Lt, "boundary"),
    ast.Gt: (ast.GtE, "boundary"),
    ast.GtE: (ast.Gt, "boundary"),
    ast.Eq: (ast.NotEq, "boundary"),
    ast.NotEq: (ast.Eq, "boundary"),
    ast.In: (ast.NotIn, "boundary"),
    ast.NotIn: (ast.In, "boundary"),
}
BOOL_FLIP = {ast.And: ast.Or, ast.Or: ast.And}
BIN_FLIP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add, ast.Div: ast.Mult}

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Reviewer Fixtures",
    "GIT_AUTHOR_EMAIL": "fixtures@example.com",
    "GIT_COMMITTER_NAME": "Reviewer Fixtures",
    "GIT_COMMITTER_EMAIL": "fixtures@example.com",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00 +0000",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00 +0000",
}


@dataclass(frozen=True)
class Edit:
    file: str
    start: int
    end: int
    replacement: str
    kind: str


@dataclass(frozen=True)
class Site:
    edit: Edit
    lineno: int


def offset(source: str, lineno: int, col: int) -> int:
    lines = source.splitlines(keepends=True)
    return sum(len(line) for line in lines[: lineno - 1]) + col


def span(source: str, node: ast.AST) -> tuple[int, int]:
    return (
        offset(source, node.lineno, node.col_offset),
        offset(source, node.end_lineno, node.end_col_offset),
    )


def apply_edits(source: str, edits: list[Edit]) -> str:
    for edit in sorted(edits, key=lambda item: item.start, reverse=True):
        source = source[: edit.start] + edit.replacement + source[edit.end :]
    return source


def python_files(repo: Path) -> list[Path]:
    return sorted(
        path
        for path in repo.rglob("*.py")
        if "tests" not in path.parts and "__pycache__" not in path.parts
    )


def function_ranges(tree: ast.AST) -> list[tuple[str, int, int]]:
    ranges: list[tuple[str, int, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ranges.append((node.name, node.lineno, node.end_lineno or node.lineno))
    return ranges


def containing_function(tree: ast.AST, line: int) -> tuple[int, int]:
    best = (line, line)
    for _, start, end in function_ranges(tree):
        if start <= line <= end:
            if best == (line, line) or end - start < best[1] - best[0]:
                best = (start, end)
    return best


def mutation_sites(repo: Path) -> list[Site]:
    sites: list[Site] = []
    for path in python_files(repo):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        relative = path.relative_to(repo).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                flip = COMPARE_FLIP.get(type(node.ops[0]))
                if flip is None:
                    continue
                new_op, kind = flip
                left = ast.get_source_segment(source, node.left)
                right = ast.get_source_segment(source, node.comparators[0])
                if not left or not right:
                    continue
                start, end = span(source, node)
                sites.append(
                    Site(
                        Edit(relative, start, end, f"{left} {_op_symbol(new_op)} {right}", kind),
                        node.lineno,
                    )
                )
            elif isinstance(node, ast.BoolOp):
                new_op = BOOL_FLIP.get(type(node.op))
                parts = [ast.get_source_segment(source, value) for value in node.values]
                if new_op is None or not all(parts):
                    continue
                start, end = span(source, node)
                joined = f" {_op_symbol(new_op)} ".join(parts)
                sites.append(Site(Edit(relative, start, end, joined, "boolean"), node.lineno))
            elif isinstance(node, ast.BinOp):
                new_op = BIN_FLIP.get(type(node.op))
                left = ast.get_source_segment(source, node.left)
                right = ast.get_source_segment(source, node.right)
                if new_op is None or not left or not right:
                    continue
                start, end = span(source, node)
                sites.append(
                    Site(
                        Edit(relative, start, end, f"{left} {_op_symbol(new_op)} {right}", "arithmetic"),
                        node.lineno,
                    )
                )
            elif isinstance(node, ast.If):
                test = node.test
                if isinstance(test, ast.Compare) and any(
                    isinstance(op, (ast.Is, ast.IsNot)) for op in test.ops
                ):
                    start, end = span(source, test)
                    replacement = "False" if isinstance(test.ops[0], ast.Is) else "True"
                    sites.append(Site(Edit(relative, start, end, replacement, "guard"), node.lineno))
            elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
                value = node.slice.value
                if isinstance(value, int) and not isinstance(value, bool):
                    new_value = {0: 1, 1: 0, -1: 0}.get(value)
                    if new_value is None:
                        continue
                    start, end = span(source, node.slice)
                    sites.append(
                        Site(Edit(relative, start, end, str(new_value), "index"), node.lineno)
                    )
    return sites


def clean_sites(repo: Path) -> list[Site]:
    swaps: list[Site] = []
    extractions: list[Site] = []
    for path in python_files(repo):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        relative = path.relative_to(repo).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                swap = {
                    ast.Lt: ast.Gt,
                    ast.Gt: ast.Lt,
                    ast.LtE: ast.GtE,
                    ast.GtE: ast.LtE,
                    ast.Eq: ast.Eq,
                    ast.NotEq: ast.NotEq,
                }.get(type(node.ops[0]))
                left = ast.get_source_segment(source, node.left)
                right = ast.get_source_segment(source, node.comparators[0])
                if swap is None or not left or not right:
                    continue
                start, end = span(source, node)
                swaps.append(
                    Site(
                        Edit(relative, start, end, f"{right} {_op_symbol(swap)} {left}", "refactor"),
                        node.lineno,
                    )
                )
            elif isinstance(node, ast.Return) and node.value is not None:
                if node.lineno != node.end_lineno:
                    continue
                if isinstance(node.value, (ast.Name, ast.Constant)):
                    continue
                expression = ast.get_source_segment(source, node.value)
                if not expression or "_review_value" in source:
                    continue
                start, end = span(source, node)
                indent = " " * node.col_offset
                replacement = f"_review_value = {expression}\n{indent}return _review_value"
                extractions.append(Site(Edit(relative, start, end, replacement, "refactor"), node.lineno))
    chosen = swaps[:3] + extractions[:3]
    return chosen


def _op_symbol(op: type) -> str:
    return {
        ast.Lt: "<",
        ast.LtE: "<=",
        ast.Gt: ">",
        ast.GtE: ">=",
        ast.Eq: "==",
        ast.NotEq: "!=",
        ast.In: "in",
        ast.NotIn: "not in",
        ast.And: "and",
        ast.Or: "or",
        ast.Add: "+",
        ast.Sub: "-",
        ast.Mult: "*",
        ast.Div: "/",
        ast.FloorDiv: "//",
    }[op]


def run_tests(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        TEST_COMMAND.split(),
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=120,
    )


def copy_fixture(repo: Path, destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(repo, destination)


def init_base(work: Path) -> str:
    env = {**os.environ, **GIT_ENV}
    subprocess.run(["git", "init", "-q"], cwd=work, check=True, env=env)
    subprocess.run(["git", "add", "-A"], cwd=work, check=True, env=env)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=work, check=True, env=env)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=work, check=True, capture_output=True, text=True, env=env
    ).stdout.strip()


def commit_head(work: Path, base: str) -> str:
    env = {**os.environ, **GIT_ENV}
    subprocess.run(["git", "add", "-A"], cwd=work, check=True, env=env)
    diff = subprocess.run(
        ["git", "diff", "--cached", "--no-color"],
        cwd=work,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout
    subprocess.run(["git", "commit", "-qm", "head"], cwd=work, check=True, env=env)
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=work, check=True, capture_output=True, text=True, env=env
    ).stdout.strip()
    return json.dumps({"diff": diff, "base_commit": base, "head_commit": head})


def try_edit(repo: Path, edit: Edit) -> tuple[bool, str]:
    """Return (kept, payload). kept means tests changed from pass to fail."""
    with tempfile.TemporaryDirectory(prefix="reviewer-build-") as tmp:
        work = Path(tmp) / "repo"
        copy_fixture(repo, work)
        base = init_base(work)
        target = work / edit.file
        source = target.read_text(encoding="utf-8")
        mutated = apply_edits(source, [edit])
        try:
            compile(mutated, str(target), "exec")
        except SyntaxError:
            return False, ""
        target.write_text(mutated, encoding="utf-8")
        if run_tests(work).returncode == 0:
            return False, ""
        return True, commit_head(work, base)


def build_repo(name: str) -> list[dict]:
    repo = FIXTURES / name
    split = REPO_SPLIT[name]
    base_check = run_tests(repo)
    if base_check.returncode != 0:
        raise SystemExit(f"fixture {name} tests do not pass:\n{base_check.stderr}")

    cases: list[dict] = []
    bug_sites = mutation_sites(repo)
    by_kind: dict[str, list[Site]] = {}
    for site in bug_sites:
        by_kind.setdefault(site.edit.kind, []).append(site)
    for sites in by_kind.values():
        sites.sort(key=lambda item: (item.edit.file, item.lineno, item.edit.start))
    order = sorted(by_kind)
    accepted = 0
    index = 0
    while accepted < BUGS_PER_REPO and any(by_kind.values()):
        kind = order[index % len(order)]
        index += 1
        if not by_kind[kind]:
            continue
        site = by_kind[kind].pop(0)
        kept, payload = try_edit(repo, site.edit)
        if not kept:
            continue
        data = json.loads(payload)
        head_source = (repo / site.edit.file).read_text(encoding="utf-8")
        tree = ast.parse(apply_edits(head_source, [site.edit]))
        start, end = containing_function(tree, site.lineno)
        accepted += 1
        cases.append(
            {
                "id": f"{name}-bug-{accepted:03d}",
                "repo": name,
                "repo_license": "MIT",
                "base_commit": data["base_commit"],
                "head_commit": data["head_commit"],
                "split": split,
                "label": "bug",
                "bug_type": site.edit.kind,
                "diff": data["diff"],
                "changed_files": [site.edit.file],
                "expected_file": site.edit.file,
                "expected_start": start,
                "expected_end": end,
                "test_command": TEST_COMMAND,
                "fixture": name,
            }
        )

    clean = 0
    for site in clean_sites(repo):
        if clean >= CLEAN_PER_REPO:
            break
        with tempfile.TemporaryDirectory(prefix="reviewer-clean-") as tmp:
            work = Path(tmp) / "repo"
            copy_fixture(repo, work)
            base = init_base(work)
            target = work / site.edit.file
            target.write_text(
                apply_edits(target.read_text(encoding="utf-8"), [site.edit]), encoding="utf-8"
            )
            if run_tests(work).returncode != 0:
                continue
            payload = commit_head(work, base)
        data = json.loads(payload)
        clean += 1
        head_source = (repo / site.edit.file).read_text(encoding="utf-8")
        tree = ast.parse(apply_edits(head_source, [site.edit]))
        start, end = containing_function(tree, site.lineno)
        cases.append(
            {
                "id": f"{name}-clean-{clean:03d}",
                "repo": name,
                "repo_license": "MIT",
                "base_commit": data["base_commit"],
                "head_commit": data["head_commit"],
                "split": split,
                "label": "clean",
                "bug_type": "refactor",
                "diff": data["diff"],
                "changed_files": [site.edit.file],
                "expected_file": site.edit.file,
                "expected_start": start,
                "expected_end": end,
                "test_command": TEST_COMMAND,
                "fixture": name,
            }
        )
    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description="Build reviewer eval cases")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    all_cases: list[dict] = []
    for name in sorted(REPO_SPLIT):
        cases = build_repo(name)
        bugs = sum(1 for case in cases if case["label"] == "bug")
        cleans = sum(1 for case in cases if case["label"] == "clean")
        print(f"{name}: {bugs} bug, {cleans} clean", file=sys.stderr)
        all_cases.extend(cases)

    all_cases.sort(key=lambda case: case["id"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(all_cases, indent=2) + "\n", encoding="utf-8")
    bugs = sum(1 for case in all_cases if case["label"] == "bug")
    cleans = sum(1 for case in all_cases if case["label"] == "clean")
    print(f"wrote {len(all_cases)} cases ({bugs} bug, {cleans} clean) to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
