"""Architect agent: decides which files to write/change and in what order."""

import logging

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field, ValidationError, field_validator

from ..llm.parsing import extract_json
from ..runtime.workspace import Workspace
from .common import agent_model, get_emit, history_messages, load_prompt, run_llm, system
from .state import BuildState, PlannedFile

log = logging.getLogger("forge.agents")

FORBIDDEN = {"src/main.tsx"}


class PlanFile(BaseModel):
    path: str
    purpose: str = ""
    depends_on: list[str] = Field(default_factory=list)

    @field_validator("path")
    @classmethod
    def _check_path(cls, v: str) -> str:
        v = v.strip().lstrip("./")
        if not v.startswith("src/") or ".." in v:
            raise ValueError(f"path must be inside src/: {v}")
        if not v.endswith((".ts", ".tsx", ".css")):
            raise ValueError(f"unsupported file type: {v}")
        return v


class Plan(BaseModel):
    files: list[PlanFile]
    delete: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)


def order_files(files: list[PlannedFile]) -> list[list[PlannedFile]]:
    """Group files into dependency levels (topological). Each level can be written in parallel.

    Dependencies on files outside the plan are ignored; cycles are broken by
    releasing the remaining files in plan order.
    """
    by_path = {f["path"]: f for f in files}
    pending = {
        p: {d for d in f["depends_on"] if d in by_path and d != p} for p, f in by_path.items()
    }
    levels: list[list[PlannedFile]] = []
    done: set[str] = set()
    while pending:
        ready = [p for p, deps in pending.items() if deps <= done]
        if not ready:  # cycle
            ready = [next(iter(pending))]
        levels.append([by_path[p] for p in ready])
        done.update(ready)
        for p in ready:
            pending.pop(p)
    return levels


def _ensure_app(plan: Plan, intent: str) -> None:
    """A new app always gets an App.tsx, the component main.tsx renders."""
    paths = {f.path for f in plan.files}
    if intent == "new_app" and "src/App.tsx" not in paths:
        plan.files.append(
            PlanFile(
                path="src/App.tsx",
                purpose="Root component composing the app",
                depends_on=[f.path for f in plan.files],
            )
        )


def _request_context(state: BuildState, ws: Workspace, intent: str) -> tuple[str, str]:
    """The rules for this kind of request, and what the Architect is shown."""
    if intent == "new_app":
        mode_rules = "This is a NEW app: replace the starter template. Plan every file needed."
        context = (
            f"Product spec:\n\n{state.get('spec', '')}\n\nUser request: {state['user_message']}"
        )
        return mode_rules, context
    mode_rules = (
        "This is an EDIT of the existing app: change as few files as possible. "
        "`depends_on` may reference existing files. If no file needs to change "
        "(for example the user only asks to rebuild or re-check the app), return "
        "an empty `files` list."
    )
    app_context = state.get("project_context") or ""
    context = (
        (f"{app_context}\n\n" if app_context else "")
        + f"Current project files:\n\n{ws.snapshot(max_chars=40_000)}\n\n"
        f"User request: {state['user_message']}"
    )
    return mode_rules, context


def _valid_files(items: list) -> list[PlanFile]:
    """The planned files that are valid. Invalid entries (e.g. package.json) are dropped
    instead of failing the whole plan."""
    valid = []
    for item in items:
        try:
            f = PlanFile.model_validate(item)
        except ValidationError:
            continue
        if f.path not in FORBIDDEN:
            valid.append(f)
    return valid


def parse_plan(text: str, intent: str) -> Plan:
    """The plan in the model's output. Raises ValueError (or a parsing error) when it has none."""
    raw = extract_json(text)
    if isinstance(raw, list):  # model returned just the files array
        raw = {"files": raw}
    valid = _valid_files(raw.get("files", []))
    if not valid and (intent == "new_app" or raw.get("files")):
        raise ValueError("plan contains no valid files under src/")
    if not valid:
        # An edit that needs no code changes ("try building it again"):
        # skip the Coder's work and go straight to the build check.
        log.info("architect: no files to change; going straight to the build check")
    return Plan(
        files=valid, delete=raw.get("delete") or [], dependencies=raw.get("dependencies") or []
    )


async def architect_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    await emit(
        {"type": "agent_start", "agent": "architect", "label": "Designing the file structure"}
    )
    ws = Workspace(state["project_id"])
    intent = state.get("intent", "new_app")
    mode_rules, context = _request_context(state, ws, intent)
    msgs = [
        system(load_prompt("architect").format(mode_rules=mode_rules)),
        *history_messages(state.get("history", []), 4),
        HumanMessage(context),
    ]
    llm = agent_model(config, "architect", temperature=0)

    plan: Plan | None = None
    last_error = ""
    for attempt in range(2):
        text = await run_llm(llm, msgs, emit, "architect")
        try:
            plan = parse_plan(text, intent)
            break
        except (ValueError, ValidationError, AttributeError, TypeError) as e:
            last_error = str(e)[:800]
            log.warning(
                "architect: invalid plan (attempt %d): %s | output starts: %r",
                attempt + 1,
                last_error,
                text[:300],
            )
            msgs += [
                AIMessage(text),
                HumanMessage(
                    f"That was not valid. Error: {last_error}\nRespond with ONLY the JSON object."
                ),
            ]
    if plan is None:
        log.error("architect: no valid plan after retries")
        if intent != "new_app":
            raise RuntimeError(f"Architect could not produce a valid plan: {last_error}")
        # Last resort: a single-file app is better than nothing.
        plan = Plan(files=[PlanFile(path="src/App.tsx", purpose="The whole app in one file")])

    _ensure_app(plan, intent)
    file_plan: list[PlannedFile] = [
        {"path": f.path, "purpose": f.purpose, "depends_on": f.depends_on} for f in plan.files
    ]
    await emit(
        {
            "type": "agent_end",
            "agent": "architect",
            "detail": f"{len(file_plan)} file(s) planned"
            if file_plan or plan.delete
            else "No code changes needed",
            "files": file_plan,
        }
    )
    return {
        "file_plan": file_plan,
        "deletes": [d for d in plan.delete if d.startswith("src/")],
        "dependencies": plan.dependencies,
    }
