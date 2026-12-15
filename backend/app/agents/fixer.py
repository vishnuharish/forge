"""Fixer agent: asks the model to fix the build errors, applies its edits and commits them.

A round that is stuck (the same errors as before) runs warmer and is told what was tried.
"""

import asyncio
import difflib
import logging
import re

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from ..llm.parsing import EditError, apply_edits, parse_dependencies, parse_edits, parse_files
from ..runtime import history
from ..runtime.builder import (
    files_by_priority,
    format_errors,
)
from ..runtime.imports import exports_manifest, missing_module_notes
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
