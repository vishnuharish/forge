"""Reviewer agent: type-check and build the app, fix simple import errors without a model,
and judge the fix round that came before (see fix_judging)."""

import logging

from langchain_core.runnables import RunnableConfig

from ..config import get_settings
from ..runtime import history
from ..runtime.builder import (
    check_project,
)
from ..runtime.imports import autofix
from ..runtime.preview import preview_manager
from ..runtime.workspace import Workspace
from .common import get_emit
from .fix_judging import describe_outcome, judge_fix, undo_round
from .state import BuildState

log = logging.getLogger("forge.agents")

# Automatic import fixes, each followed by a build check (they can reveal further errors).
AUTOFIX_PASSES = 2


async def _autofix_imports(ws: Workspace, errors: list[dict], emit) -> list[dict]:
    """Fix import mismatches that have exactly one answer, without a model, and re-check.

    Runs before the fix round is judged and does not count as a round: on a CPU-bound local
    model an LLM round takes 10+ minutes, this takes one build check.
    """
    for _ in range(AUTOFIX_PASSES):
        if not errors:
            break
        result = autofix(ws, errors)
        if not result.backup:
            break
        for path in result.backup:
            content = ws.read(path)
            await emit(
                {
                    "type": "file_written",
                    "agent": "reviewer",
                    "path": path,
                    "lines": content.count("\n"),
                    "content": content,
                }
            )
        for note in result.notes:
            log.info("auto-fix: %s", note)
        shown = "; ".join(result.notes[:5]) + ("; …" if len(result.notes) > 5 else "")
        await emit(
            {
                "type": "status",
                "agent": "reviewer",
                "message": f"Fixed {len(result.notes)} import problem(s) automatically: {shown}",
            }
        )
        await history.commit(ws, "Fix imports", list(result.backup))
        errors = [e.to_dict() for e in await check_project(ws)]
    return errors


async def reviewer_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    rnd = state.get("fix_round", 0)
    await emit(
        {
            "type": "agent_start",
            "agent": "reviewer",
            "label": "Type-checking and building" + (f" (after fix {rnd})" if rnd else ""),
        }
    )
    ws = Workspace(state["project_id"])
    await preview_manager.ensure_installed(state["project_id"])
    errors = [e.to_dict() for e in await check_project(ws)]
    errors = await _autofix_imports(ws, errors, emit)
    update: dict = {}
    undone = False
    if rnd:
        before = state.get("build_errors") or []
        verdict = judge_fix(before, errors)
        outcome = describe_outcome(verdict, before, errors)
        backup = state.get("fix_backup") or {}
        if verdict == "worse" and backup:
            await undo_round(ws, backup, rnd, emit)
            await emit(
                {
                    "type": "warning",
                    "message": f"Fix round {rnd} {outcome[0].lower() + outcome[1:]}, so it was undone",
                }
            )
            outcome += "; it was undone"
            errors, undone = before, True  # the files are back to the state these errors describe
        log.info("fix round %d: %s", rnd, outcome)
        attempts = [dict(a) for a in state.get("fix_attempts", [])]
        if attempts and attempts[-1].get("round") == rnd:
            attempts[-1].update(outcome=outcome, verdict=verdict)
        update = {"fix_attempts": attempts, "fix_backup": {}}
    if errors:
        await emit({"type": "build", "status": "errors", "errors": errors[:20]})
        detail = f"{len(errors)} error(s) found" + (f"; fix round {rnd} undone" if undone else "")
    else:
        await emit({"type": "build", "status": "ok"})
        detail = "Build passed"
    await emit({"type": "agent_end", "agent": "reviewer", "detail": detail})
    return {"build_errors": errors, **update}


def should_fix(state: BuildState) -> str:
    if state.get("build_errors") and state.get("fix_round", 0) < get_settings().max_fix_rounds:
        return "fixer"
    return "responder"
