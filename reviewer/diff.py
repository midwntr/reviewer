from __future__ import annotations

import re
from dataclasses import dataclass

from .models import FileChange, Hunk, HunkLine

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class _FileBuilder:
    path: str
    old_path: str | None
    hunks: list[Hunk]


def _strip_prefix(path: str) -> str | None:
    path = path.strip()
    if path == "/dev/null":
        return None
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def parse_diff(text: str) -> tuple[FileChange, ...]:
    """Parse a unified diff (git style) into file changes with hunks."""
    files: list[FileChange] = []
    lines = text.splitlines()
    index = 0
    current: _FileBuilder | None = None
    old_path: str | None = None
    new_path: str | None = None

    while index < len(lines):
        line = lines[index]
        if line.startswith("diff --git "):
            if current is not None:
                files.append(FileChange(current.path, current.old_path, tuple(current.hunks)))
            parts = line.split(" ")
            old_path = _strip_prefix(parts[2]) if len(parts) > 2 else None
            new_path = _strip_prefix(parts[3]) if len(parts) > 3 else None
            current = None
            index += 1
            continue
        if line.startswith("--- "):
            old_path = _strip_prefix(line[4:])
            index += 1
            continue
        if line.startswith("+++ "):
            new_path = _strip_prefix(line[4:])
            if new_path is not None:
                current = _FileBuilder(new_path, old_path, [])
            index += 1
            continue
        match = _HUNK_RE.match(line)
        if match and current is not None:
            old_start = int(match.group(1))
            old_len = int(match.group(2)) if match.group(2) is not None else 1
            new_start = int(match.group(3))
            new_len = int(match.group(4)) if match.group(4) is not None else 1
            index += 1
            hunk_lines: list[HunkLine] = []
            old_lineno = old_start
            new_lineno = new_start
            while index < len(lines):
                body = lines[index]
                if body.startswith("@@") or body.startswith("diff --git"):
                    break
                if body.startswith("\\"):
                    index += 1
                    continue
                kind = body[:1]
                text = body[1:]
                if kind == "+":
                    hunk_lines.append(HunkLine("+", text, None, new_lineno))
                    new_lineno += 1
                elif kind == "-":
                    hunk_lines.append(HunkLine("-", text, old_lineno, None))
                    old_lineno += 1
                elif kind == " " or body == "":
                    hunk_lines.append(HunkLine(" ", text, old_lineno, new_lineno))
                    old_lineno += 1
                    new_lineno += 1
                else:
                    break
                index += 1
            current.hunks.append(Hunk(old_start, old_len, new_start, new_len, tuple(hunk_lines)))
            continue
        index += 1

    if current is not None:
        files.append(FileChange(current.path, current.old_path, tuple(current.hunks)))
    return tuple(files)


def render_diff(changes: tuple[FileChange, ...]) -> str:
    """Render parsed file changes back to a unified diff."""
    out: list[str] = []
    for change in changes:
        old_path = change.old_path or change.path
        out.append(f"diff --git a/{old_path} b/{change.path}")
        out.append(f"--- a/{old_path}" if change.old_path else "--- /dev/null")
        out.append(f"+++ b/{change.path}")
        for hunk in change.hunks:
            out.append(
                f"@@ -{hunk.old_start},{hunk.old_len} +{hunk.new_start},{hunk.new_len} @@"
            )
            for line in hunk.lines:
                out.append(f"{line.kind}{line.text}")
    return "\n".join(out) + "\n"
