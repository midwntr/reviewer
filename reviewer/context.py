from __future__ import annotations

import ast
from pathlib import Path

from .models import ChangedFunction, Context, FileChange


def _iter_python_files(repo_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in repo_dir.rglob("*.py")
        if ".git" not in path.parts and "__pycache__" not in path.parts
    )


def _relative(path: Path, repo_dir: Path) -> str:
    return path.relative_to(repo_dir).as_posix()


def _function_ranges(tree: ast.AST) -> list[tuple[str, str, int, int, bool]]:
    ranges: list[tuple[str, str, int, int, bool]] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.stack: list[str] = []

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def _add(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            qualname = ".".join([*self.stack, node.name])
            start = node.lineno
            end = getattr(node, "end_lineno", None) or node.lineno
            ranges.append((node.name, qualname, start, end, isinstance(node, ast.AsyncFunctionDef)))
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._add(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._add(node)

    Visitor().visit(tree)
    return ranges


def changed_functions(repo_dir: Path, changes: tuple[FileChange, ...]) -> tuple[ChangedFunction, ...]:
    found: list[ChangedFunction] = []
    for change in changes:
        path = repo_dir / change.path
        if not path.exists():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        added = {line.new_lineno for line in change.added_lines if line.new_lineno is not None}
        for name, qualname, start, end, is_async in _function_ranges(tree):
            if any(start <= line <= end for line in added):
                found.append(
                    ChangedFunction(
                        file=change.path,
                        name=name,
                        qualname=qualname,
                        start_line=start,
                        end_line=end,
                        is_async=is_async,
                    )
                )
    return tuple(found)


def _references(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add(alias.name.split(".")[-1])
                if alias.asname:
                    names.add(alias.asname)
    return names


def _is_test_file(path: Path) -> bool:
    name = path.name
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or "tests" in path.parts
    )


def find_callers(repo_dir: Path, functions: tuple[ChangedFunction, ...]) -> dict[str, tuple[str, ...]]:
    wanted = {function.name for function in functions}
    callers: dict[str, set[str]] = {name: set() for name in wanted}
    for path in _iter_python_files(repo_dir):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        relative = _relative(path, repo_dir)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                target = node.func
                name = target.id if isinstance(target, ast.Name) else (
                    target.attr if isinstance(target, ast.Attribute) else None
                )
                if name in wanted:
                    callers[name].add(relative)
    return {name: tuple(sorted(files)) for name, files in callers.items() if files}


def find_related_tests(repo_dir: Path, functions: tuple[ChangedFunction, ...]) -> dict[str, tuple[str, ...]]:
    by_file: dict[str, set[str]] = {}
    for function in functions:
        by_file.setdefault(function.file, set())
        names = {function.name}
        for path in _iter_python_files(repo_dir):
            if not _is_test_file(path):
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            if names & _references(tree):
                by_file[function.file].add(_relative(path, repo_dir))
    return {file: tuple(sorted(tests)) for file, tests in by_file.items() if tests}


def gather_context(repo_dir: str | Path, changes: tuple[FileChange, ...]) -> Context:
    repo_path = Path(repo_dir)
    functions = changed_functions(repo_path, changes)
    callers = find_callers(repo_path, functions)
    tests = find_related_tests(repo_path, functions)
    return Context(
        changed_functions=functions,
        callers=tuple(sorted(callers.items())),
        related_tests=tuple(sorted(tests.items())),
        changed_file=changes[0].path if changes else "",
    )
