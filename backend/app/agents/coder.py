"""Coder agent: writes each planned file, in dependency order, parallel within a level."""

import asyncio
import json
from collections.abc import Coroutine
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from ..llm.parsing import (
    EditError,
    apply_edits,
    parse_dependencies,
    parse_edits,
    parse_files,
    strip_fence,
)
from ..runtime import history
from ..runtime.imports import exports_manifest
from ..runtime.preview import preview_manager
from ..runtime.workspace import Workspace, WorkspaceError
from .architect import order_files
from .common import (
    agent_is_local,
    agent_model,
    get_emit,
    human_imitation,
    load_prompt,
    run_llm,
    system,
)
from .live import make_streamer
from .state import BuildState, PlannedFile

BASE_PACKAGES = {"react", "react-dom", "react-router-dom", "lucide-react"}
KEEP_ON_NEW_APP = {"src/main.tsx", "src/index.css", "src/vite-env.d.ts"}
SHARED_TYPES = "src/types.ts"


def extra_packages(ws: Workspace) -> list[str]:
    try:
        pkg = json.loads((ws.root / "package.json").read_text())
    except (OSError, ValueError):
        return []
    return sorted(set(pkg.get("dependencies", {})) - BASE_PACKAGES)


def extra_packages_text(ws: Workspace) -> str:
    extra = extra_packages(ws)
    return (", " + ", ".join(extra)) if extra else ""


def extract_file(text: str, path: str) -> str | None:
    files = parse_files(text)
    for f in files:
        if f.path == path:
            return f.content
    if len(files) == 1:
        return files[0].content
    body = strip_fence(text.strip())
    if any(k in body for k in ("import ", "export ", "function ", "@import", "const ")):
        return body.strip("\n") + "\n"
    return None


async def install_dependencies(project_id: str, deps: list[str], emit) -> None:
    if not deps:
        return
    ws = Workspace(project_id)
    missing = [d for d in deps if d not in extra_packages(ws) and d not in BASE_PACKAGES]
    if not missing:
        return
    await emit({"type": "status", "agent": "coder", "message": f"Installing {', '.join(missing)}"})
    err = await preview_manager.add_dependencies(project_id, missing)
    if err:
        await emit({"type": "warning", "message": f"npm install failed for {missing}: {err[:300]}"})


async def write_level(jobs: list[Coroutine[Any, Any, None]]) -> None:
    """Write one level's files at the same time. On the first failure, stop the others (their
    output would be thrown away) and wait until they have stopped, so nothing is still being
    written when the run commits its files; then raise that failure."""
    tasks = [asyncio.create_task(job) for job in jobs]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    for task in tasks:
        if not task.cancelled() and (error := task.exception()):
            raise error


async def coder_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    ws = Workspace(state["project_id"])
    plan = state.get("file_plan", [])
    intent = state.get("intent", "new_app")
    await emit({"type": "agent_start", "agent": "coder", "label": f"Writing {len(plan)} file(s)"})

    # Housekeeping: deletions and dependency installs happen before code is written.
    planned = {f["path"] for f in plan}
    to_delete = set(state.get("deletes", []))
    if intent == "new_app":
        to_delete |= {p for p in ws.source_files() if p not in planned and p not in KEEP_ON_NEW_APP}
    for rel in sorted(to_delete - KEEP_ON_NEW_APP):
        try:
            ws.remove(rel)
            await emit({"type": "file_deleted", "path": rel})
        except WorkspaceError:
            pass
    deps = list(state.get("dependencies", []))
    await install_dependencies(state["project_id"], deps, emit)

    if to_delete - KEEP_ON_NEW_APP:
        await history.commit(ws, "Remove files that are no longer used")

    if not plan:  # e.g. "build it again": nothing to write, go on to the build check
        await emit({"type": "agent_end", "agent": "coder", "detail": "No files to write"})
        return {"written_files": [], "dependencies": sorted(set(deps))}

    # Human imitation: a commit per file, as a developer would. Off: one commit for the run.
    per_file_commits = human_imitation(config)
    llm = agent_model(config, "coder", temperature=0.2, max_tokens=12_000)
    sem = asyncio.Semaphore(1 if agent_is_local(config, "coder") else 4)
    style = load_prompt("style")
    plan_text = "\n".join(f"- {f['path']}: {f['purpose']}" for f in plan)
    written: list[str] = []
    committed: set[str] = set()  # files that got their own commit (human imitation on)
    new_deps: list[str] = []
    if state.get("spec"):  # a new app: the Planner's spec, plus the request in the user's words
        # (the spec may summarise away exact details such as mock data, names and amounts)
        brief = (
            f"Product spec:\n{state['spec']}\n\n"
            f"Original request (follow its exact details):\n{state['user_message']}"
        )
    else:  # an edit: what the app is, what changed before, and what is asked now
        app_context = state.get("project_context") or ""
        brief = (
            f"{app_context}\n\n" if app_context else ""
        ) + f"User request (the change to make now): {state['user_message']}"

    async def generate(path: str, parts: list[str], template: str) -> str:
        prompt = load_prompt(template).format(
            path=path, extra_packages=extra_packages_text(ws), style=style
        )
        streamer = make_streamer(ws, emit, "coder", config)
        await streamer.start(path)
        return await run_llm(
            llm,
            [system(prompt), HumanMessage("\n\n".join(parts))],
            emit,
            "coder",
            meta={"path": path},
            on_text=streamer,
        )

    async def write_one(f: PlannedFile) -> None:
        async with sem:
            path = f["path"]
            try:
                current = ws.read(path)
            except (OSError, WorkspaceError):
                current = None
            # Existing files in an edit get small SEARCH/REPLACE diffs, like a developer would.
            edit_mode = intent != "new_app" and current is not None

            dep_paths = [d for d in f["depends_on"] if d != path]
            parts = [brief, f"File plan for this change:\n{plan_text}"]
            # Built now, not before the loop: on local models files are written one at a time,
            # so each file sees the real exports of every file written before it.
            manifest = exports_manifest(ws, [p for p in ws.source_files() if p != path])
            if manifest:
                parts.append(
                    "Project files that exist now and their exports. Import only from these or from "
                    "files in the file plan, with these exact names (`default X` means "
                    "`import X from`; `type X` means `import type { X } from`). A planned file "
                    "that is not listed is not written yet: follow its purpose.\n" + manifest
                )
            if dep_paths:
                parts.append(
                    "Files this one imports from (use their exact exports):\n\n"
                    + ws.snapshot(dep_paths, max_chars=30_000)
                )
            # The app's data model, so new code and mock data use its real types.
            if (
                path != SHARED_TYPES
                and SHARED_TYPES not in dep_paths
                and ws.exists_file(SHARED_TYPES)
            ):
                parts.append(
                    "The app's shared types (use them where they fit):\n\n"
                    + ws.snapshot([SHARED_TYPES], max_chars=8_000)
                )
            if edit_mode:
                parts.append(
                    f'Current content of {path}:\n<file path="{path}">\n{current}\n</file>'
                )
                parts.append(f"Now change `{path}` — {f['purpose']}")
            else:
                parts.append(f"Now write `{path}` — {f['purpose']}")

            text = await generate(path, parts, "coder_edit" if edit_mode else "coder")
            content: str | None = None
            if edit_mode and (blocks := parse_edits(text).get(path)) and not parse_files(text):
                try:
                    content = apply_edits(current or "", blocks)
                except EditError as e:
                    await emit(
                        {
                            "type": "status",
                            "agent": "coder",
                            "message": f"Diff for {path} didn't apply ({e}); rewriting the file",
                        }
                    )
                    parts[-1] = f"Now write the complete updated `{path}` — {f['purpose']}"
                    text = await generate(path, parts, "coder")
            if content is None:
                content = extract_file(text, path)
            if content is None:
                await emit({"type": "warning", "message": f"Coder returned no code for {path}"})
                return

            ws.write(path, content)
            written.append(path)
            new_deps.extend(parse_dependencies(text))
            await emit(
                {
                    "type": "file_written",
                    "agent": "coder",
                    "path": path,
                    "lines": content.count("\n"),
                    "content": content,
                }
            )
            if per_file_commits:
                is_new = current is None or intent == "new_app"
                message = history.file_commit_message(path, f["purpose"], is_new)
                # Shielded: if a sibling's failure cancels this file now, the commit still runs.
                await asyncio.shield(history.commit(ws, message, [path]))
                committed.add(path)

    try:
        for level in order_files(plan):
            await write_level([write_one(f) for f in level])
    finally:
        # One commit for the files written and not yet committed: every file when human
        # imitation is off, and on a stop or failure any file cut off before its own commit.
        if leftover := [p for p in written if p not in committed]:
            prefix = "Build" if intent == "new_app" else "Edit"
            message = history.request_commit_message(prefix, state["user_message"])
            await asyncio.shield(history.commit(ws, message, leftover))

    await install_dependencies(state["project_id"], new_deps, emit)
    await emit({"type": "agent_end", "agent": "coder", "detail": f"Wrote {len(written)} file(s)"})
    return {"written_files": written, "dependencies": sorted(set(deps + new_deps))}
