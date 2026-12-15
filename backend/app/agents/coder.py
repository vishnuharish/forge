"""Coder agent: writes each planned file, in dependency order, parallel within a level."""

import asyncio
import json
from collections.abc import Coroutine
from dataclasses import dataclass, field
from typing import Any

from langchain_core.language_models import BaseChatModel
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
    Emit,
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


def request_brief(state: BuildState) -> str:
    """What every file of the run is written for."""
    if state.get("spec"):  # a new app: the Planner's spec, plus the request in the user's words
        # (the spec may summarise away exact details such as mock data, names and amounts)
        return (
            f"Product spec:\n{state['spec']}\n\n"
            f"Original request (follow its exact details):\n{state['user_message']}"
        )
    # An edit: what the app is, what changed before, and what is asked now.
    app_context = state.get("project_context") or ""
    return (
        f"{app_context}\n\n" if app_context else ""
    ) + f"User request (the change to make now): {state['user_message']}"


def file_prompt(
    ws: Workspace, f: PlannedFile, brief: str, plan_text: str, current: str | None
) -> list[str]:
    """The parts of the prompt for one file. `current` is its content when it is edited."""
    path = f["path"]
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
    if path != SHARED_TYPES and SHARED_TYPES not in dep_paths and ws.exists_file(SHARED_TYPES):
        parts.append(
            "The app's shared types (use them where they fit):\n\n"
            + ws.snapshot([SHARED_TYPES], max_chars=8_000)
        )
    if current is not None:
        parts.append(f'Current content of {path}:\n<file path="{path}">\n{current}\n</file>')
        parts.append(f"Now change `{path}` — {f['purpose']}")
    else:
        parts.append(f"Now write `{path}` — {f['purpose']}")
    return parts


async def remove_unused_files(
    ws: Workspace, state: BuildState, plan: list[PlannedFile], emit: Emit
) -> bool:
    """Delete the files the Architect dropped (and, for a new app, every old source file that is
    not planned). True if any file was removed."""
    planned = {f["path"] for f in plan}
    to_delete = set(state.get("deletes", []))
    if state.get("intent", "new_app") == "new_app":
        to_delete |= {p for p in ws.source_files() if p not in planned and p not in KEEP_ON_NEW_APP}
    for rel in sorted(to_delete - KEEP_ON_NEW_APP):
        try:
            ws.remove(rel)
            await emit({"type": "file_deleted", "path": rel})
        except WorkspaceError:
            pass
    return bool(to_delete - KEEP_ON_NEW_APP)


@dataclass
class _CoderRun:
    """One Coder run: what every file needs, and what has been written so far."""

    ws: Workspace
    config: RunnableConfig
    emit: Emit
    llm: BaseChatModel
    intent: str
    brief: str
    plan_text: str
    per_file_commits: bool  # human imitation: a commit per file, as a developer would
    sem: asyncio.Semaphore
    style: str = field(default_factory=lambda: load_prompt("style"))
    written: list[str] = field(default_factory=list)
    committed: set[str] = field(default_factory=set)  # files that got their own commit
    new_deps: list[str] = field(default_factory=list)

    async def generate(self, path: str, parts: list[str], template: str) -> str:
        prompt = load_prompt(template).format(
            path=path, extra_packages=extra_packages_text(self.ws), style=self.style
        )
        streamer = make_streamer(self.ws, self.emit, "coder", self.config)
        await streamer.start(path)
        return await run_llm(
            self.llm,
            [system(prompt), HumanMessage("\n\n".join(parts))],
            self.emit,
            "coder",
            meta={"path": path},
            on_text=streamer,
        )

    async def write_file(self, f: PlannedFile) -> None:
        async with self.sem:
            path = f["path"]
            try:
                current = self.ws.read(path)
            except (OSError, WorkspaceError):
                current = None
            # Existing files in an edit get small SEARCH/REPLACE diffs, like a developer would.
            edit_mode = self.intent != "new_app" and current is not None
            parts = file_prompt(
                self.ws, f, self.brief, self.plan_text, current if edit_mode else None
            )
            content, text = await self._new_content(f, parts, current or "", edit_mode)
            if content is None:
                await self.emit(
                    {"type": "warning", "message": f"Coder returned no code for {path}"}
                )
                return
            is_new = current is None or self.intent == "new_app"
            await self._save(f, content, text, is_new)

    async def _new_content(
        self, f: PlannedFile, parts: list[str], current: str, edit_mode: bool
    ) -> tuple[str | None, str]:
        """The file's new content (None if the model wrote no code) and the model's output."""
        path = f["path"]
        text = await self.generate(path, parts, "coder_edit" if edit_mode else "coder")
        if edit_mode and (blocks := parse_edits(text).get(path)) and not parse_files(text):
            try:
                return apply_edits(current, blocks), text
            except EditError as e:
                await self.emit(
                    {
                        "type": "status",
                        "agent": "coder",
                        "message": f"Diff for {path} didn't apply ({e}); rewriting the file",
                    }
                )
                parts[-1] = f"Now write the complete updated `{path}` — {f['purpose']}"
                text = await self.generate(path, parts, "coder")
        return extract_file(text, path), text

    async def _save(self, f: PlannedFile, content: str, text: str, is_new: bool) -> None:
        path = f["path"]
        self.ws.write(path, content)
        self.written.append(path)
        self.new_deps.extend(parse_dependencies(text))
        await self.emit(
            {
                "type": "file_written",
                "agent": "coder",
                "path": path,
                "lines": content.count("\n"),
                "content": content,
            }
        )
        if self.per_file_commits:
            message = history.file_commit_message(path, f["purpose"], is_new)
            # Shielded: if a sibling's failure cancels this file now, the commit still runs.
            await asyncio.shield(history.commit(self.ws, message, [path]))
            self.committed.add(path)

    async def commit_leftovers(self, user_message: str) -> None:
        """One commit for the files written and not yet committed: every file when human
        imitation is off, and on a stop or failure any file cut off before its own commit."""
        if leftover := [p for p in self.written if p not in self.committed]:
            prefix = "Build" if self.intent == "new_app" else "Edit"
            message = history.request_commit_message(prefix, user_message)
            await asyncio.shield(history.commit(self.ws, message, leftover))


async def coder_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    ws = Workspace(state["project_id"])
    plan = state.get("file_plan", [])
    await emit({"type": "agent_start", "agent": "coder", "label": f"Writing {len(plan)} file(s)"})

    # Housekeeping: deletions and dependency installs happen before code is written.
    removed = await remove_unused_files(ws, state, plan, emit)
    deps = list(state.get("dependencies", []))
    await install_dependencies(state["project_id"], deps, emit)
    if removed:
        await history.commit(ws, "Remove files that are no longer used")

    if not plan:  # e.g. "build it again": nothing to write, go on to the build check
        await emit({"type": "agent_end", "agent": "coder", "detail": "No files to write"})
        return {"written_files": [], "dependencies": sorted(set(deps))}

    run = _CoderRun(
        ws=ws,
        config=config,
        emit=emit,
        llm=agent_model(config, "coder", temperature=0.2, max_tokens=12_000),
        intent=state.get("intent", "new_app"),
        brief=request_brief(state),
        plan_text="\n".join(f"- {f['path']}: {f['purpose']}" for f in plan),
        per_file_commits=human_imitation(config),
        sem=asyncio.Semaphore(1 if agent_is_local(config, "coder") else 4),
    )
    try:
        for level in order_files(plan):
            await write_level([run.write_file(f) for f in level])
    finally:
        await run.commit_leftovers(state["user_message"])

    await install_dependencies(state["project_id"], run.new_deps, emit)
    await emit(
        {"type": "agent_end", "agent": "coder", "detail": f"Wrote {len(run.written)} file(s)"}
    )
    return {"written_files": run.written, "dependencies": sorted(set(deps + run.new_deps))}
