"""Judging a fix round: did it help, and undoing it when it made the build worse.

Each fix round is judged against the errors before it. A round that makes the build worse is
undone, and the next round is told what was tried so it does something different.
"""

import logging
from collections import Counter

from ..runtime import history
from ..runtime.builder import (
    error_code,
    is_syntax_error,
)
from ..runtime.workspace import Workspace, WorkspaceError

log = logging.getLogger("forge.agents")

_STAGE = {0: "syntax", 1: "type", 2: "build"}


def _stage(errors: list[dict]) -> int:
    """How far the build got. tsc reports type errors only once there are no syntax errors,
    and vite only runs once tsc passes, so fixing one stage can reveal more errors in the next."""
    if not errors:
        return 3
    if any(is_syntax_error(e) for e in errors):
        return 0
    if any(error_code(e) for e in errors):
        return 1
    return 2


def _signature(errors: list[dict]) -> Counter:
    # Lines shift when code is edited, so compare errors by file and message only.
    return Counter((e.get("file") or "", str(e.get("message", "")).split("\n")[0]) for e in errors)


def judge_fix(before: list[dict], after: list[dict]) -> str:
    """'fixed', 'better', 'changed', 'same' or 'worse'."""
    if not after:
        return "fixed"
    stage_before, stage_after = _stage(before), _stage(after)
    if stage_after != stage_before:
        return "better" if stage_after > stage_before else "worse"
    if _signature(after) == _signature(before):
        return "same"
    new_files = {e.get("file") for e in after} - {e.get("file") for e in before}
    if len(after) > len(before) or new_files:
        return "worse"
    return "better" if len(after) < len(before) else "changed"


def describe_outcome(verdict: str, before: list[dict], after: list[dict]) -> str:
    n_before, n_after = len(before), len(after)
    stage_before, stage_after = _stage(before), _stage(after)
    if verdict == "fixed":
        return "fixed all errors"
    if verdict == "same":
        return "no effect: the same errors remain"
    if verdict == "changed":
        return f"the errors changed but did not go down ({n_after} now)"
    if stage_after > stage_before:
        return (
            f"progress: the {_STAGE[stage_before]} errors are fixed; "
            f"now {n_after} {_STAGE[stage_after]} error(s)"
        )
    if verdict == "better":
        return f"partly fixed: {n_before} -> {n_after} errors"
    if stage_after < stage_before:
        return f"made the build worse: it added {_STAGE[stage_after]} errors ({n_after} now)"
    return f"made the build worse: {n_before} -> {n_after} errors"


async def undo_round(ws: Workspace, backup: dict[str, str | None], rnd: int, emit) -> None:
    for path, old in backup.items():
        try:
            if old is None:
                ws.remove(path)
                await emit({"type": "file_deleted", "path": path})
            else:
                ws.write(path, old)
                await emit(
                    {
                        "type": "file_written",
                        "agent": "reviewer",
                        "path": path,
                        "lines": old.count("\n"),
                        "content": old,
                    }
                )
        except (OSError, WorkspaceError) as e:
            log.warning("could not restore %s: %s", path, e)
    await history.commit(ws, f"Revert fix round {rnd}: it made the build worse", list(backup))
