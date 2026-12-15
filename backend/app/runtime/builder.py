"""Runs type-check + build for a project and parses the errors."""

import asyncio
import re
from dataclasses import asdict, dataclass

from ..config import get_settings
from .workspace import Workspace, WorkspaceError


@dataclass
class BuildError:
    """One error from tsc or Vite; `file` is "" when the output names none."""

    file: str
    line: int
    message: str
    column: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


# src/App.tsx(12,5): error TS2322: Type ...
_TSC_RE = re.compile(r"^(?P<file>[^\s(][^(]*)\((?P<line>\d+),(?P<col>\d+)\): error (?P<msg>.+)$")
# Vite/rollup: "src/App.tsx (12:5): ..." or "file: /abs/src/App.tsx:12:5"
_VITE_RE = re.compile(
    r"(?P<file>src/[\w./\-\[\]]+?\.(?:tsx?|jsx?|css))[:( ]+(?P<line>\d+)(?:[:,](?P<col>\d+))?"
)
# TS1xxx are syntax errors, TS17xxx JSX syntax errors. While a file has them, tsc reports
# nothing else, and they usually cause the other symptoms in that file.
_SYNTAX_CODE_RE = re.compile(r"\bTS(?:1\d{3}|17\d{3})\b")
_CODE_RE = re.compile(r"\bTS\d+\b")
MAX_MESSAGE_CHARS = 1200


async def _run(cmd: list[str], cwd, timeout: int) -> tuple[int, str]:
    """Exit code and combined output; a command that takes too long is killed and fails."""
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        return 1, f"command timed out after {timeout}s: {' '.join(cmd)}"
    return proc.returncode or 0, out.decode(errors="replace")


def parse_tsc(output: str) -> list[BuildError]:
    """The errors in tsc's output, each with the indented lines that explain it."""
    errors: list[BuildError] = []
    for raw in output.splitlines():
        m = _TSC_RE.match(raw.strip())
        if m:
            errors.append(
                BuildError(m["file"].strip(), int(m["line"]), m["msg"].strip(), int(m["col"]))
            )
        elif errors and _explains_last_error(raw, errors[-1]):
            errors[-1].message += "\n" + raw.strip()
    return errors


def _explains_last_error(raw: str, last: BuildError) -> bool:
    """tsc explains an error on indented lines below it; they often name the real cause
    ("Property 'password' is missing in type …"). Kept up to MAX_MESSAGE_CHARS."""
    return raw[:1] in (" ", "\t") and bool(raw.strip()) and len(last.message) < MAX_MESSAGE_CHARS


def parse_vite(output: str) -> list[BuildError]:
    """Vite stops at the first error: one BuildError, with the file and line when it names them."""
    if "error" not in output.lower():
        return []
    m = _VITE_RE.search(output)
    # Keep the most informative chunk of output as the message.
    lines = [line for line in output.splitlines() if line.strip() and "vite v" not in line]
    err_idx = next((i for i, line in enumerate(lines) if "error" in line.lower()), 0)
    message = "\n".join(lines[err_idx : err_idx + 8])[:1500]
    if m:
        return [BuildError(m["file"], int(m["line"]), message, int(m["col"] or 0))]
    return [BuildError("", 0, message)]


async def check_project(ws: Workspace) -> list[BuildError]:
    """Type-check then build. Returns [] if the project builds cleanly."""
    timeout = get_settings().build_timeout_seconds
    code, out = await _run(["npx", "--no-install", "tsc", "--noEmit", "-p", "."], ws.root, timeout)
    if code != 0:
        errors = parse_tsc(out)
        return errors or [BuildError("", 0, out[-1500:])]
    code, out = await _run(
        ["npx", "--no-install", "vite", "build", "--logLevel", "error", "--outDir", ".vite/check"],
        ws.root,
        timeout,
    )
    if code != 0:
        return parse_vite(out) or [BuildError("", 0, out[-1500:])]
    return []


def is_syntax_error(error: dict | BuildError) -> bool:
    """True for TS1xxx and TS17xxx errors (see _SYNTAX_CODE_RE)."""
    message = error["message"] if isinstance(error, dict) else error.message
    return bool(_SYNTAX_CODE_RE.search(message.split("\n")[0]))


def error_code(error: dict | BuildError) -> str:
    """The error's TS code ("TS2304"), or "" for errors without one (Vite's)."""
    message = error["message"] if isinstance(error, dict) else error.message
    m = _CODE_RE.search(message)
    return m.group(0) if m else ""


def _code_frame(lines: list[str], line: int, column: int, context: int) -> str:
    """The error line and its neighbours, numbered, with `>` on the line and `^` at the column."""
    first, last = max(1, line - context), min(len(lines), line + context)
    width = len(str(last))
    rows = []
    for n in range(first, last + 1):
        rows.append(f"{'>' if n == line else ' '} {n:>{width}} | {lines[n - 1]}")
        if n == line and column > 0:
            rows.append(f"  {' ' * width} | {' ' * (column - 1)}^")
    return "```\n" + "\n".join(rows) + "\n```"


def files_by_priority(errors: list[dict]) -> list[str]:
    """Files with errors, the ones with syntax errors first (they hide the other errors)."""
    files: list[str] = []
    for e in errors:
        if e.get("file") and e["file"] not in files:
            files.append(e["file"])
    return sorted(
        files, key=lambda f: not any(is_syntax_error(e) for e in errors if e.get("file") == f)
    )


def format_errors(
    ws: Workspace, errors: list[dict], *, limit: int = 25, frames: int = 10, context: int = 3
) -> str:
    """Build errors as the Fixer should read them: grouped by file, files with syntax errors
    first, and the first `frames` errors with a numbered code frame so a small model can see
    *where* each one is (the rest are listed without, to leave room for the files)."""
    by_file: dict[str, list[dict]] = {}
    for e in errors[:limit]:
        by_file.setdefault(e.get("file") or "", []).append(e)
    out: list[str] = []
    framed = 0
    for path in files_by_priority(errors[:limit]) + ([""] if "" in by_file else []):
        errs = sorted(by_file[path], key=lambda e: (not is_syntax_error(e), e.get("line") or 0))
        lines = _file_lines(ws, path)
        out.append(f"### {path or '(no file reported)'}")
        if any(is_syntax_error(e) for e in errs):
            out.append(
                "This file has syntax errors. Fix them first: they cause the other errors "
                "here. The real mistake is often a few lines BEFORE the reported line "
                "(an unclosed JSX tag, bracket, brace or parenthesis)."
            )
        for e in errs:
            line, col = e.get("line") or 0, e.get("column") or 0
            out.append(_error_line(e))
            if lines and 0 < line <= len(lines) and framed < frames:
                out.append(_code_frame(lines, line, col, context))
                framed += 1
        out.append("")
    return "\n".join(out).rstrip()


def _file_lines(ws: Workspace, path: str) -> list[str] | None:
    """The file's lines for code frames; None when there is no file or it cannot be read."""
    if not path:
        return None
    try:
        return ws.read(path).removesuffix("\n").split("\n")
    except (OSError, WorkspaceError):
        return None


def _error_line(error: dict) -> str:
    """'- line 12, column 5: <message>', the message's own lines indented under it."""
    line, col = error.get("line") or 0, error.get("column") or 0
    where = (f"line {line}" + (f", column {col}" if col else "")) if line else "build"
    message = str(error.get("message", "")).replace("\n", "\n  ")
    return f"- {where}: {message}"
