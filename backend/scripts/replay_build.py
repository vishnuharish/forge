"""Replay a generated app's build: export one of its commits to a scratch folder, run the real
type check and build on it, then Forge's automatic import fixes, and print what each step found.

Nothing in the project changes. Useful to see why a run needed fix rounds, or to check a change
to the import fixes against a real app.

    cd backend && uv run python -m scripts.replay_build <project id> [<commit>]

The commit defaults to HEAD; pick one from the Code tab's History or `git log` in
backend/workspace/<project id>/. The project needs its node_modules (open its preview once).
"""

import asyncio
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.agents.reviewer import AUTOFIX_PASSES
from app.config import get_settings
from app.runtime.builder import BuildError, check_project
from app.runtime.imports import autofix
from app.runtime.workspace import Workspace


def export_commit(project_dir: Path, commit: str, dest: Path) -> None:
    """The commit's files in `dest`, sharing the project's installed node_modules."""
    dest.mkdir()
    archive = subprocess.run(
        ["git", "archive", commit], cwd=project_dir, check=True, capture_output=True
    ).stdout
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive, check=True)
    (dest / "node_modules").symlink_to(project_dir / "node_modules")


def show(title: str, errors: list[BuildError]) -> None:
    print(f"\n{title}: {len(errors)} error(s)")
    for e in errors:
        first_line = e.message.partition("\n")[0]
        print(f"  {e.file or '?'}:{e.line} {first_line[:160]}")


async def replay(project_id: str, commit: str) -> None:
    project_dir = get_settings().workspace_dir / project_id
    # npm writes this file last, so an install that was cut off does not count.
    if not (project_dir / "node_modules" / ".package-lock.json").exists():
        sys.exit(
            f"{project_dir} has no complete node_modules: open the project's preview once first"
        )
    with tempfile.TemporaryDirectory() as scratch:
        export_commit(project_dir, commit, Path(scratch) / project_id)
        ws = Workspace(project_id, root=Path(scratch))
        start = time.monotonic()
        errors = await check_project(ws)
        show(f"Build of {commit}", errors)
        for n in range(1, AUTOFIX_PASSES + 1):
            if not errors:
                break
            result = autofix(ws, [e.to_dict() for e in errors])
            if not result.backup:
                print(f"\nAutomatic fixes, pass {n}: nothing with a single safe answer")
                break
            print(f"\nAutomatic fixes, pass {n}:")
            for note in result.notes:
                print(f"  {note}")
            errors = await check_project(ws)
            show(f"Build after pass {n}", errors)
        print(f"\n{time.monotonic() - start:.1f}s. Errors left go to the Fixer in a real run.")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    asyncio.run(replay(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else "HEAD"))
