"""Git history per project: small, human-style commits as the agents work."""

import asyncio
import logging

from .workspace import Workspace

log = logging.getLogger(__name__)

AUTHOR = ["-c", "user.name=Forge Agent", "-c", "user.email=agent@forge.local"]
GITIGNORE = "node_modules/\ndist/\n.vite/\n"


async def _git(ws: Workspace, *args: str) -> tuple[int, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "git",
            *AUTHOR,
            *args,
            cwd=str(ws.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError:  # git not installed: history is optional
        return 127, "git not found"
    try:
        out, _ = await proc.communicate()
    except asyncio.CancelledError:
        # Let git finish before giving up the project's lock: killing it would leave
        # .git/index.lock behind, and a git still running would hold it, either way making
        # the next commit fail. Its commands here take well under a second. Keep reading its
        # output while waiting: with a full pipe git would block and never exit. Shielded, so a
        # second cancel cannot stop the reading either.
        await asyncio.shield(proc.communicate())
        raise
    return proc.returncode or 0, out.decode(errors="replace")


async def init_repo(ws: Workspace) -> None:
    (ws.root / ".gitignore").write_text(GITIGNORE)
    code, out = await _git(ws, "init", "-q", "-b", "main")
    if code != 0:
        log.warning("git init failed: %s", out)
        return
    await commit(ws, "Initial commit from template", paths=None)


_locks: dict[str, asyncio.Lock] = {}


async def commit(ws: Workspace, message: str, paths: list[str] | None = None) -> bool:
    """Stage `paths` (or everything) and commit. No-op when nothing changed.

    Serialised per project: parallel coders would otherwise fight over .git/index.lock.
    """
    if not (ws.root / ".git").is_dir():
        return False
    async with _locks.setdefault(str(ws.root), asyncio.Lock()):
        return await _commit_unlocked(ws, message, paths)


async def _commit_unlocked(ws: Workspace, message: str, paths: list[str] | None) -> bool:
    code, _ = await _git(ws, "add", "-A", "--", *(paths or ["."]))
    if code != 0:
        return False
    code, _ = await _git(ws, "diff", "--cached", "--quiet")
    if code == 0:
        return False  # nothing staged
    code, out = await _git(ws, "commit", "-q", "-m", message)
    if code != 0:
        log.warning("git commit failed: %s", out)
    return code == 0


async def log_entries(ws: Workspace, limit: int = 50) -> list[dict]:
    if not (ws.root / ".git").is_dir():
        return []
    code, out = await _git(
        ws, "log", f"-{limit}", "--pretty=format:%h%x1f%an%x1f%aI%x1f%s", "--name-only"
    )
    if code != 0:
        return []
    entries = []
    for chunk in out.strip().split("\n\n"):
        lines = chunk.strip().split("\n")
        if not lines or "\x1f" not in lines[0]:
            continue
        h, author, date, subject = lines[0].split("\x1f", 3)
        entries.append(
            {
                "hash": h,
                "author": author,
                "date": date,
                "message": subject,
                "files": [path for path in lines[1:] if path],
            }
        )
    return entries


def request_commit_message(prefix: str, request: str) -> str:
    """'Build: a todo app with dark mode' — one commit for a whole run's files."""
    first_line = request.strip().split("\n", 1)[0].strip() or "changes"
    subject = f"{prefix}: {first_line}"
    return subject if len(subject) <= 72 else subject[:69] + "..."


def file_commit_message(path: str, purpose: str, is_new: bool) -> str:
    """'Add TodoList component' / 'Update App: purple header' — like a developer would write."""
    name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    kind = (
        "component"
        if path.endswith(".tsx") and name[:1].isupper()
        else "hook"
        if name.startswith("use")
        else "styles"
        if path.endswith(".css")
        else ""
    )
    subject = f"{'Add' if is_new else 'Update'} {name}{' ' + kind if kind else ''}"
    purpose = purpose.strip().rstrip(".")
    if purpose and not is_new:
        subject += f": {purpose[:1].lower()}{purpose[1:]}"
    return subject[:72]
