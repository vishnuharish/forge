"""Reviewer (type-check + build) and Fixer agents: the self-healing loop.

Each fix round is judged against the errors before it. A round that makes the build worse is
undone, and the next round is told what was tried so it does something different.
"""

import asyncio
import difflib
import logging
import re
from collections import Counter

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from ..config import get_settings
from ..llm.parsing import EditError, apply_edits, parse_dependencies, parse_edits, parse_files
from ..runtime import history
from ..runtime.builder import (
    check_project,
    error_code,
    files_by_priority,
    format_errors,
    is_syntax_error,
)
from ..runtime.imports import autofix, exports_manifest, missing_module_notes
from ..runtime.preview import preview_manager
from ..runtime.workspace import PROTECTED_FILES, Workspace, WorkspaceError
from .coder import KEEP_ON_NEW_APP, extra_packages_text, install_dependencies
from .common import agent_model, get_emit, human_imitation, load_prompt, run_llm, system
from .live import make_streamer
from .state import BuildState

log = logging.getLogger("forge.agents")

_IMPORT_RE = re.compile(r"""from\s+["'](@/|\./|\.\./)([^"']+)["']""")
UNEDITABLE = {"src/main.tsx"} | PROTECTED_FILES
# A retry after a failed round runs warmer, so the model doesn't produce the same fix again.
STUCK_TEMPERATURE = 0.3
# When stuck, ask for the whole file only if a small local model can rewrite it in one go.
FULL_FILE_MAX_LINES = 200
ATTEMPT_DIFF_CHARS = 1_500
# Automatic import fixes, each followed by a build check (they can reveal further errors).
AUTOFIX_PASSES = 2
_STAGE = {0: "syntax", 1: "type", 2: "build"}


# ------------------------------------------------------------------ judging a fix round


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


def _outcome(verdict: str, before: list[dict], after: list[dict]) -> str:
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


async def _undo(ws: Workspace, backup: dict[str, str | None], rnd: int, emit) -> None:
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
        outcome = _outcome(verdict, before, errors)
        backup = state.get("fix_backup") or {}
        if verdict == "worse" and backup:
            await _undo(ws, backup, rnd, emit)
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


# ------------------------------------------------------------------ the fixer


def _related_files(ws: Workspace, error_files: list[str]) -> list[str]:
    """Erroring files plus the local files they import (one level deep)."""
    all_src = set(ws.source_files())
    result: list[str] = []
    for f in error_files:
        if f in all_src and f not in result:
            result.append(f)
    for f in list(result):
        try:
            text = ws.read(f)
        except (OSError, WorkspaceError):
            continue
        for _prefix, target in _IMPORT_RE.findall(text):
            for cand in all_src:
                if cand.rsplit(".", 1)[0].endswith(target.lstrip("./")) and cand not in result:
                    result.append(cand)
    return result


def _collect_updates(ws: Workspace, text: str) -> tuple[dict[str, str], dict[str, str]]:
    """New file contents from the model's output, and the paths whose edits did not apply."""
    updates: dict[str, str] = {f.path: f.content for f in parse_files(text)}
    failed: dict[str, str] = {}
    # Full files first, then SEARCH/REPLACE diffs (applied on top of the current content).
    for path, blocks in parse_edits(text).items():
        try:
            base = updates[path] if path in updates else ws.read(path)
            updates[path] = apply_edits(base, blocks)
        except (OSError, WorkspaceError, EditError) as e:
            failed[path] = str(e) if isinstance(e, EditError) else "the file does not exist"
    return updates, failed


def _change_summary(ws: Workspace, backup: dict[str, str | None]) -> str:
    """A short diff of what a fix round changed, so later rounds know what was already tried."""
    parts = []
    for path, old in backup.items():
        if old is None:
            parts.append(f"created {path}")
            continue
        try:
            new = ws.read(path)
        except (OSError, WorkspaceError):
            continue
        diff = difflib.unified_diff(
            old.split("\n"), new.split("\n"), f"a/{path}", f"b/{path}", n=1, lineterm=""
        )
        parts.append("\n".join(diff))
    text = "\n".join(parts)
    return text if len(text) <= ATTEMPT_DIFF_CHARS else text[:ATTEMPT_DIFF_CHARS] + "\n... (cut)"


def _attempts_text(attempts: list[dict]) -> str:
    if not attempts:
        return ""
    lines = ["Earlier fix attempts in this run. They did not fully work: do not repeat them."]
    for a in attempts:
        files = ", ".join(a.get("files") or []) or "nothing (its edits could not be applied)"
        lines.append(
            f"\nRound {a['round']} changed {files}. Result: {a.get('outcome', 'unknown')}."
        )
        if a.get("change"):
            lines.append(f"```diff\n{a['change']}\n```")
    return "\n".join(lines)


def _stuck_instruction(ws: Workspace, focus: str | None) -> str:
    try:
        small = focus is not None and ws.read(focus).count("\n") <= FULL_FILE_MAX_LINES
    except (OSError, WorkspaceError):
        small = False
    if small:
        return (
            f"The last attempt did not work. Take a different approach: find the real cause, "
            f"and output the COMPLETE corrected `{focus}` as a <file> block "
            f"(no SEARCH/REPLACE for it)."
        )
    return (
        "The last attempt did not work. Take a different approach: find the real cause. "
        "Make each SEARCH several whole lines, copied exactly from the file."
    )


async def fixer_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    rnd = state.get("fix_round", 0) + 1
    await emit(
        {"type": "agent_start", "agent": "fixer", "label": f"Fixing build errors (round {rnd})"}
    )
    ws = Workspace(state["project_id"])
    errors = state.get("build_errors", [])
    error_files = [e["file"] for e in errors if e.get("file")]
    paths = _related_files(ws, error_files) if error_files else ws.source_files()
    if not paths:
        paths = ws.source_files()
    snapshot = ws.snapshot(paths, max_chars=50_000)
    shown = [p for p in paths if f'<file path="{p}">' in snapshot]
    attempts = list(state.get("fix_attempts", []))
    stuck = bool(attempts) and attempts[-1].get("verdict") in ("same", "worse")
    focus = next((f for f in files_by_priority(errors) if f in shown), None)

    app_context = state.get("project_context") or (
        f"Product spec:\n{state['spec']}" if state.get("spec") else ""
    )
    manifest = exports_manifest(ws, ws.source_files())
    parts = [
        app_context,
        f"Build errors to fix:\n\n{format_errors(ws, errors)}",
        missing_module_notes(ws, errors),
        (
            "Project files and their exports (import these with exactly these names; "
            "`default X` means `import X from`):\n" + manifest
        )
        if manifest
        else "",
        _attempts_text(attempts),
        "Relevant files (the only existing files you may change; line numbers are not "
        f"part of the files):\n\n{snapshot}",
        "Other project files (not shown, do not change them): "
        + (", ".join(p for p in ws.source_files() if p not in shown) or "none"),
        _stuck_instruction(ws, focus) if stuck else "",
    ]
    human = "\n\n".join(p for p in parts if p)
    prompt = load_prompt("fixer").format(
        extra_packages=extra_packages_text(ws), style=load_prompt("style")
    )
    llm = agent_model(
        config, "fixer", temperature=STUCK_TEMPERATURE if stuck else 0, max_tokens=12_000
    )
    messages = [system(prompt), HumanMessage(human)]
    text = await run_llm(
        llm, messages, emit, "fixer", on_text=make_streamer(ws, emit, "fixer", config)
    )
    updates, failed = _collect_updates(ws, text)
    dependencies = parse_dependencies(text)

    # An edit that didn't apply would waste the round: ask once for those files in full.
    retry = [p for p in failed if p in shown]
    if retry:
        await emit(
            {
                "type": "status",
                "agent": "fixer",
                "message": f"Edit for {', '.join(retry)} didn't apply; asking for the complete file",
            }
        )
        reasons = "\n".join(f"- {p}: {failed[p]}" for p in retry)
        follow_up = HumanMessage(
            f"These edits could not be applied:\n{reasons}\n\nOutput the COMPLETE corrected "
            f"content of {', '.join(f'`{p}`' for p in retry)}, each as a <file> block."
        )
        text = await run_llm(
            llm,
            [*messages, AIMessage(text), follow_up],
            emit,
            "fixer",
            on_text=make_streamer(ws, emit, "fixer", config),
        )
        for f in parse_files(text):
            if f.path in failed:
                updates[f.path] = f.content
                failed.pop(f.path)
        dependencies += parse_dependencies(text)
    for path, reason in failed.items():
        await emit({"type": "warning", "message": f"Could not apply fix to {path}: {reason}"})

    written: list[str] = []
    committed: set[str] = set()  # files that got their own commit (human imitation on)
    backup: dict[str, str | None] = {}
    first = errors[0]["message"].split("\n")[0] if errors else ""
    first = re.sub(r"^(error\s+)?TS\d+:\s*", "", first).rstrip(".")
    error_summary = (first[:1].lower() + first[1:]) if first else "build errors"
    try:
        for path, content in updates.items():
            if path in UNEDITABLE or path in KEEP_ON_NEW_APP - {"src/index.css"}:
                continue
            exists = ws.exists_file(path)
            if exists and path not in shown:
                # It never saw this file, so a rewrite would be blind (this broke working files).
                await emit(
                    {
                        "type": "warning",
                        "message": f"Skipped {path}: the Fixer was not shown this file",
                    }
                )
                continue
            old = ws.read(path) if exists else None
            if old == content:
                continue
            try:
                ws.write(path, content)
            except WorkspaceError as e:
                await emit({"type": "warning", "message": str(e)})
                continue
            backup[path] = old
            written.append(path)
            await emit(
                {
                    "type": "file_written",
                    "agent": "fixer",
                    "path": path,
                    "lines": content.count("\n"),
                    "content": content,
                }
            )
            if human_imitation(config):  # a commit per file, as a developer would
                name = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                subject = f"Fix {name}: {error_summary}"
                message = subject if len(subject) <= 72 else subject[:69] + "..."
                # Shielded: a stop now still records the file it has just written.
                await asyncio.shield(history.commit(ws, message, [path]))
                committed.add(path)
    finally:
        # One commit for the files written and not yet committed: the whole round when human
        # imitation is off, and on a stop any file cut off before its own commit.
        if leftover := [p for p in written if p not in committed]:
            await asyncio.shield(history.commit(ws, f"Fix build errors (round {rnd})", leftover))
    await install_dependencies(state["project_id"], dependencies, emit)
    log.info(
        "fix round %d: changed %s%s",
        rnd,
        ", ".join(written) or "nothing",
        " (retry after no progress)" if stuck else "",
    )
    attempts.append(
        {
            "round": rnd,
            "files": written,
            "errors_before": len(errors),
            "change": _change_summary(ws, backup),
            "outcome": "not checked yet",
            "verdict": "",
        }
    )
    await emit({"type": "agent_end", "agent": "fixer", "detail": f"Updated {len(written)} file(s)"})
    return {
        "fix_round": rnd,
        "written_files": sorted(set(state.get("written_files", []) + written)),
        "fix_attempts": attempts,
        "fix_backup": backup,
    }
