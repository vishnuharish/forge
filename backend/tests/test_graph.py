"""Runs the full LangGraph pipeline with fake LLMs and a fake build step."""

import json
import shutil

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from pydantic import Field

from app.agents import graph as graph_mod
from app.agents import reviewer as reviewer_mod
from app.agents.router import project_is_fresh
from app.runtime.builder import BuildError
from app.runtime.workspace import Workspace

PLAN = {
    "files": [
        {"path": "src/types.ts", "purpose": "types", "depends_on": []},
        {"path": "src/App.tsx", "purpose": "root", "depends_on": ["src/types.ts"]},
        {"path": "package.json", "purpose": "should be dropped", "depends_on": []},
    ],
    "delete": [],
    "dependencies": [],
}


@pytest.fixture
def ws():
    w = Workspace("p1")
    w.create_from_template()
    return w


@pytest.fixture
def fake_runtime(monkeypatch):
    """No npm: installs are no-ops and the build result is scripted per test."""
    results: list[list[BuildError]] = []

    async def fake_check(_ws):
        return results.pop(0) if results else []

    async def noop(*_a, **_kw):
        return ""

    monkeypatch.setattr(reviewer_mod, "check_project", fake_check)
    monkeypatch.setattr(reviewer_mod.preview_manager, "ensure_installed", noop)
    monkeypatch.setattr(reviewer_mod.preview_manager, "add_dependencies", noop)
    return results


def models(**responses):
    return {agent: FakeListChatModel(responses=r) for agent, r in responses.items()}


async def run(ws, message, fakes, history=None, human_imitation=True):
    events: list[dict] = []

    async def emit(e):
        events.append(e)

    state = await graph_mod.run_build(
        ws.root.name, message, history or [], emit, {}, fakes, human_imitation=human_imitation
    )
    return state, events


async def test_new_app_flow(ws, fake_runtime):
    fakes = models(
        planner=["## App\nA todo app"],
        architect=[json.dumps(PLAN)],
        coder=[
            '<file path="src/types.ts">export type Todo = { id: string };</file>',
            '```tsx\n<file path="src/App.tsx">export default function App() { return null }</file>\n```',
        ],
        responder=["Built your todo app!"],
    )
    state, events = await run(ws, "build a todo app", fakes)

    assert state["intent"] == "new_app"
    assert state["reply"] == "Built your todo app!"
    assert ws.read("src/types.ts").startswith("export type Todo")
    assert "export default function App" in ws.read("src/App.tsx")
    assert '"name": "forge-app"' in ws.read("package.json")  # protected, untouched
    agents = [e["agent"] for e in events if e["type"] == "agent_start"]
    assert agents == ["router", "planner", "architect", "coder", "reviewer", "responder"]
    assert any(e["type"] == "token" for e in events)


async def test_fix_loop_is_bounded(ws, fake_runtime):
    err = [BuildError("src/App.tsx", 1, "TS2304: Cannot find name 'x'.")]
    fake_runtime.extend([err, err, err, err, err])  # never fixed
    fakes = models(
        planner=["spec"],
        architect=[json.dumps({"files": [{"path": "src/App.tsx", "purpose": "root"}]})],
        coder=['<file path="src/App.tsx">x</file>'],
        fixer=['<file path="src/App.tsx">still broken</file>'],
        responder=["Sorry, errors remain."],
    )
    state, events = await run(ws, "build it", fakes)
    assert state["fix_round"] == 3
    assert [e["agent"] for e in events if e["type"] == "agent_start"].count("fixer") == 3
    assert state["build_errors"]


async def test_fix_loop_recovers(ws, fake_runtime):
    fake_runtime.extend([[BuildError("src/App.tsx", 1, "boom")], []])
    fakes = models(
        planner=["spec"],
        architect=["not json at all", json.dumps({"files": [{"path": "src/App.tsx"}]})],
        coder=['<file path="src/App.tsx">bad</file>'],
        fixer=['<file path="src/App.tsx">export default function App() { return null }\n</file>'],
        responder=["Fixed and done."],
    )
    state, _ = await run(ws, "build it", fakes)
    assert state["fix_round"] == 1 and state["build_errors"] == []
    assert "export default" in ws.read("src/App.tsx")


@pytest.mark.parametrize("human_imitation", [True, False])
async def test_live_typing_follows_the_runs_mode(ws, fake_runtime, human_imitation):
    """On: the Coder and Fixer type live. Off: no typing, but the same files are written."""
    fake_runtime.extend([[BuildError("src/App.tsx", 1, "boom")], []])
    fakes = models(
        planner=["spec"],
        architect=[json.dumps({"files": [{"path": "src/types.ts"}, {"path": "src/App.tsx"}]})],
        coder=[
            '<file path="src/types.ts">export type Todo = { id: string };</file>',
            '<file path="src/App.tsx">bad</file>',
        ],
        fixer=['<file path="src/App.tsx">export default function App() { return null }\n</file>'],
        responder=["Done."],
    )
    state, events = await run(ws, "build it", fakes, human_imitation=human_imitation)

    typing = [
        (e["type"], e["agent"])
        for e in events
        if e["type"] == "file_stream" or (e["type"] == "file_start" and e.get("live", True))
    ]
    if human_imitation:
        assert {
            ("file_start", "coder"),
            ("file_stream", "coder"),
            ("file_start", "fixer"),
            ("file_stream", "fixer"),
        } <= set(typing)
    else:
        assert typing == []
    # Either way the timeline is told which file each agent is working on.
    started = [(e["agent"], e["path"]) for e in events if e["type"] == "file_start"]
    assert started == [
        ("coder", "src/types.ts"),
        ("coder", "src/App.tsx"),
        ("fixer", "src/App.tsx"),
    ]
    if not human_imitation:
        assert all("base" not in e for e in events if e["type"] == "file_start")
    written = [(e["agent"], e["path"]) for e in events if e["type"] == "file_written"]
    assert written == [
        ("coder", "src/types.ts"),
        ("coder", "src/App.tsx"),
        ("fixer", "src/App.tsx"),
    ]
    assert state["build_errors"] == []
    assert "export default" in ws.read("src/App.tsx")


async def test_edit_with_no_changes_goes_to_build_check(ws, fake_runtime):
    """'Try building it again': an empty plan is not an error; the build still runs."""
    ws.write("src/App.tsx", "export default function App() { return null }\n")
    fakes = models(
        router=['{"intent": "edit"}'],
        architect=['```json\n{"files": [], "delete": [], "dependencies": []}\n```'],
        responder=["The project builds cleanly."],
    )
    state, events = await run(ws, "i fixed it, try building it again", fakes)
    started = [e["agent"] for e in events if e["type"] == "agent_start"]
    assert started == ["router", "architect", "coder", "reviewer", "responder"]
    assert not [e for e in events if e["type"] == "file_written"]
    assert state["build_errors"] == [] and state["reply"] == "The project builds cleanly."


class CapturingChat(FakeListChatModel):
    """A fake model that also keeps every prompt it was sent."""

    prompts: list = Field(default_factory=list)

    async def _astream(self, messages, *args, **kwargs):
        self.prompts.append("\n".join(str(m.content) for m in messages))
        async for chunk in super()._astream(messages, *args, **kwargs):
            yield chunk


async def test_edit_keeps_the_app_context(ws, fake_runtime):
    """An edit's Coder sees the stored spec, the request and the shared types, not only the request."""
    ws.write("src/types.ts", "export interface Account { id: string; balance: number }\n")
    ws.write("src/App.tsx", "export default function App() { return null }\n")
    coder = CapturingChat(
        responses=['<file path="src/mockData.ts">export const accounts = []\n</file>'], prompts=[]
    )
    fakes = models(
        router=['{"intent": "edit"}'],
        architect=[json.dumps({"files": [{"path": "src/mockData.ts", "purpose": "mock data"}]})],
        responder=["Added mock data."],
    )
    fakes["coder"] = coder
    context = "Product spec (what this app is):\n# Banking app with accounts and transactions"
    events: list[dict] = []

    async def emit(e):
        events.append(e)

    await graph_mod.run_build(
        ws.root.name, "use mock data on the dashboard", [], emit, {}, fakes, project_context=context
    )
    prompt = coder.prompts[0]
    assert "Banking app with accounts and transactions" in prompt
    assert "use mock data on the dashboard" in prompt
    assert "export interface Account" in prompt  # the shared types


async def test_coder_sees_exports_of_files_written_before(ws, fake_runtime):
    """Each Coder call lists the real exports of the files that exist, so later files import
    them correctly (default vs named, type vs value) instead of guessing."""
    coder = CapturingChat(
        responses=[
            '<file path="src/types.ts">export type Todo = { id: string };\n'
            "export interface Filter { done: boolean }\n</file>",
            '<file path="src/App.tsx">export default function App() { return null }\n</file>',
        ],
        prompts=[],
    )
    fakes = models(
        planner=["## App\nA todo app"],
        architect=[json.dumps(PLAN)],
        responder=["Built it."],
    )
    fakes["coder"] = coder
    await run(ws, "build a todo app", fakes)

    def manifest(prompt: str) -> list[str]:
        section = prompt.split("follow its purpose.\n", 1)[1]
        return section.split("\n\n", 1)[0].split("\n")

    first, second = map(manifest, coder.prompts)
    assert first == ["src/App.tsx: default App"]  # the template's App; types.ts not written yet
    assert second == ["src/types.ts: type Filter, type Todo"]  # App.tsx is the file being written


async def test_reviewer_fixes_import_errors_without_the_fixer(ws, fake_runtime):
    """An import error with one right answer is fixed by code before the (slow) LLM fixer."""
    app = (
        'import type { useState } from "react";\n\nexport default function App() {\n'
        "  const [count] = useState(0);\n  return count;\n}\n"
    )
    fake_runtime.extend(
        [
            [
                BuildError(
                    "src/App.tsx",
                    4,
                    "TS1361: 'useState' cannot be used as a value because it "
                    "was imported using 'import type'.",
                    19,
                )
            ],
            [],  # the re-check after the automatic fix
        ]
    )
    fakes = models(
        planner=["## App\nA counter"],
        architect=[json.dumps(PLAN)],
        coder=[
            '<file path="src/types.ts">export type Count = number;\n</file>',
            f'<file path="src/App.tsx">{app}</file>',
        ],
        fixer=['<file path="src/App.tsx">should not be used</file>'],
        responder=["Built it."],
    )
    state, events = await run(ws, "build a counter", fakes)

    assert ws.read("src/App.tsx").startswith('import { useState } from "react";')
    assert state["build_errors"] == [] and state.get("fix_round", 0) == 0
    assert "fixer" not in [e["agent"] for e in events if e["type"] == "agent_start"]
    status = [e["message"] for e in events if e["type"] == "status" and e["agent"] == "reviewer"]
    assert status and status[0].startswith("Fixed 1 import problem(s) automatically")
    assert any(e["type"] == "file_written" and e["agent"] == "reviewer" for e in events)


async def test_fixer_is_told_which_module_to_create(ws, fake_runtime):
    """No file exports the names, so the Fixer gets a note saying what to create, plus the
    project's exports, and its new file fixes the build."""
    app = (
        'import { formatCurrency } from "@/utils";\n\nexport default function App() {\n'
        "  return <p>{formatCurrency(1)}</p>;\n}\n"
    )
    fake_runtime.extend(
        [
            [
                BuildError(
                    "src/App.tsx",
                    1,
                    "TS2307: Cannot find module '@/utils' or its corresponding type declarations.",
                    32,
                )
            ],
            [],  # after the Fixer (autofix had no single answer, so there is no re-check before it)
        ]
    )
    fixer = CapturingChat(
        responses=[
            '<file path="src/utils.ts">export const formatCurrency = (n: number) => `$${n}`;\n</file>'
        ],
        prompts=[],
    )
    fakes = models(
        planner=["## App\nA price tag"],
        architect=[json.dumps(PLAN)],
        coder=[
            '<file path="src/types.ts">export type Price = number;\n</file>',
            f'<file path="src/App.tsx">{app}</file>',
        ],
        responder=["Built it."],
    )
    fakes["fixer"] = fixer
    state, _ = await run(ws, "build a price tag", fakes)

    prompt = fixer.prompts[0]
    assert (
        "- `@/utils` does not exist. Create `src/utils.ts` exporting: formatCurrency. "
        "Imported by: src/App.tsx." in prompt
    )
    assert "src/types.ts: type Price" in prompt  # the exports list
    assert ws.exists_file("src/utils.ts") and state["build_errors"] == []
    assert state["fix_round"] == 1 and len(fixer.prompts) == 1


async def test_edit_and_question_routing(ws, fake_runtime):
    ws.write("src/App.tsx", "export default function App() { return <h1>Todo</h1> }\n")

    fakes = models(
        router=['{"intent": "edit"}'],
        architect=[json.dumps({"files": [{"path": "src/App.tsx", "purpose": "purple header"}]})],
        coder=[
            '<file path="src/App.tsx">export default function App() { return <h1 className="text-purple-600">Todo</h1> }</file>'
        ],
        responder=["Header is purple now."],
    )
    state, events = await run(ws, "make the header purple", fakes)
    assert state["intent"] == "edit"
    assert "planner" not in [e.get("agent") for e in events]
    assert "text-purple-600" in ws.read("src/App.tsx")

    fakes = models(router=['{"intent": "question"}'], responder=["It uses React state."])
    state, events = await run(ws, "how does state work?", fakes)
    assert state["intent"] == "question"
    assert [e["agent"] for e in events if e["type"] == "agent_start"] == ["router", "responder"]


# ---------------------------------------------------------------- the fix loop

GOOD_APP = (
    'import { Card } from "./Card";\n\nexport default function App() {\n'
    '  const total: number = "12";\n  return <Card total={total} />;\n}\n'
)
CARD = "export function Card({ total }: { total: number }) {\n  return <p>{total}</p>;\n}\n"
TYPE_ERR = BuildError(
    "src/App.tsx", 4, "TS2322: Type 'string' is not assignable to type 'number'.", 9
)


def edit_run_models(fixer):
    fakes = models(
        router=['{"intent": "edit"}'],
        architect=[json.dumps({"files": [{"path": "src/App.tsx", "purpose": "show the total"}]})],
        coder=[f'<file path="src/App.tsx">{GOOD_APP}</file>'],
        responder=["Done."],
    )
    fakes["fixer"] = fixer
    return fakes


async def test_a_fix_that_makes_things_worse_is_undone(ws, fake_runtime):
    from app.runtime import history

    await history.init_repo(ws)
    ws.write("src/Card.tsx", CARD)
    broken = (
        '<file path="src/App.tsx">export default function App() {\n  return (<div>;\n}\n</file>'
    )
    fixed = GOOD_APP.replace('"12"', "12")
    fixer = CapturingChat(
        responses=[broken, f'<file path="src/App.tsx">{fixed}</file>'], prompts=[]
    )
    fake_runtime.extend(
        [
            [TYPE_ERR],
            [
                BuildError(
                    "src/App.tsx",
                    2,
                    "TS17008: JSX element 'div' has no corresponding closing tag.",
                    11,
                ),
                BuildError("src/App.tsx", 3, "TS1381: Unexpected token.", 1),
            ],
            [],
        ]
    )
    state, events = await run(ws, "show the total", edit_run_models(fixer))

    first, second = fixer.prompts
    assert '> 4 |   const total: number = "12";' in first  # a code frame at the error
    assert "Earlier fix attempts" not in first
    assert "Round 1 changed src/App.tsx" in second and "it was undone" in second
    assert "COMPLETE corrected `src/App.tsx`" in second  # no progress: ask for the whole file
    assert any(e["type"] == "warning" and "undone" in e["message"] for e in events)
    restored = [e for e in events if e["type"] == "file_written" and e["agent"] == "reviewer"]
    assert restored and restored[0]["content"] == GOOD_APP
    assert state["fix_round"] == 2 and state["build_errors"] == []
    assert ws.read("src/App.tsx") == fixed
    log = [c["message"] for c in await history.log_entries(ws)]
    assert "Revert fix round 1: it made the build worse" in log


async def test_undone_on_the_last_round_keeps_the_better_version(ws, fake_runtime):
    ws.write("src/Card.tsx", CARD)
    syntax = [BuildError("src/App.tsx", 2, "TS1005: ')' expected.", 3)]
    fake_runtime.extend([[TYPE_ERR], [TYPE_ERR], [TYPE_ERR], syntax])
    fixer = FakeListChatModel(
        responses=[
            f'<file path="src/App.tsx">{GOOD_APP.replace("number", "string")}</file>',
            f'<file path="src/App.tsx">{GOOD_APP}</file>',
            '<file path="src/App.tsx">export default function App( {\n</file>',
        ]
    )
    state, _ = await run(ws, "show the total", edit_run_models(fixer))
    assert state["fix_round"] == 3
    assert state["build_errors"] == [TYPE_ERR.to_dict()]  # not the syntax error
    assert ws.read("src/App.tsx") == GOOD_APP
    assert [a["verdict"] for a in state["fix_attempts"]] == ["same", "same", "worse"]


async def test_an_edit_that_does_not_apply_is_retried_as_a_full_file(ws, fake_runtime):
    ws.write("src/Card.tsx", CARD)
    fake_runtime.extend([[TYPE_ERR], []])
    bad_edit = (
        '<edit path="src/App.tsx">\n<<<<<<< SEARCH\n  const total = "12";\n=======\n'
        "  const total = 12;\n>>>>>>> REPLACE\n</edit>"
    )
    fixed = GOOD_APP.replace('"12"', "12")
    fixer = FakeListChatModel(responses=[bad_edit, f'<file path="src/App.tsx">{fixed}</file>'])
    state, events = await run(ws, "show the total", edit_run_models(fixer))
    assert any(e["type"] == "status" and "didn't apply" in e["message"] for e in events)
    assert state["fix_round"] == 1 and state["build_errors"] == []
    assert ws.read("src/App.tsx") == fixed


async def test_fixer_cannot_rewrite_files_it_was_not_shown(ws, fake_runtime):
    ws.write("src/Card.tsx", CARD)
    ws.write("src/Footer.tsx", "export function Footer() {\n  return <footer>ok</footer>;\n}\n")
    fake_runtime.extend([[TYPE_ERR], []])
    fixed = GOOD_APP.replace('"12"', "12")
    fixer = FakeListChatModel(
        responses=[
            f'<file path="src/App.tsx">{fixed}</file>\n<file path="src/Footer.tsx">broken</file>'
        ]
    )
    _state, events = await run(ws, "show the total", edit_run_models(fixer))
    assert "<footer>ok</footer>" in ws.read("src/Footer.tsx")
    assert any(e["type"] == "warning" and "Skipped src/Footer.tsx" in e["message"] for e in events)
    assert ws.read("src/App.tsx") == fixed


# ---------- commits in each human imitation mode ----------

needs_git = pytest.mark.skipif(not shutil.which("git"), reason="git not installed")


async def commit_log(ws, since: int = 0) -> list[tuple[str, list[str]]]:
    """(subject, files) for each commit, oldest first, skipping the first `since`."""
    from app.runtime import history

    entries = [(c["message"], sorted(c["files"])) for c in await history.log_entries(ws)]
    return list(reversed(entries))[since:]


def new_app_with_a_fix():
    return models(
        planner=["spec"],
        architect=[
            json.dumps(
                {
                    "files": [
                        {"path": "src/types.ts", "purpose": "types"},
                        {"path": "src/App.tsx", "purpose": "root"},
                    ]
                }
            )
        ],
        coder=[
            '<file path="src/types.ts">export type Todo = { id: string };</file>',
            '<file path="src/App.tsx">bad</file>',
        ],
        fixer=['<file path="src/App.tsx">export default function App() { return null }\n</file>'],
        responder=["Done."],
    )


@needs_git
async def test_new_app_commits_each_file_with_human_imitation_on(ws, fake_runtime):
    from app.runtime import history

    await history.init_repo(ws)
    before = len(await history.log_entries(ws))
    fake_runtime.extend([[BuildError("src/App.tsx", 1, "TS2304: Cannot find name 'bad'.")], []])
    await run(ws, "build a todo app", new_app_with_a_fix(), human_imitation=True)
    assert await commit_log(ws, before) == [
        ("Add types", ["src/types.ts"]),
        ("Add App component", ["src/App.tsx"]),
        ("Fix App: cannot find name 'bad'", ["src/App.tsx"]),
    ]


@needs_git
async def test_new_app_commits_once_per_step_with_human_imitation_off(ws, fake_runtime):
    from app.runtime import history

    await history.init_repo(ws)
    before = len(await history.log_entries(ws))
    fake_runtime.extend([[BuildError("src/App.tsx", 1, "TS2304: Cannot find name 'bad'.")], []])
    await run(ws, "build a todo app\nwith dark mode", new_app_with_a_fix(), human_imitation=False)
    assert await commit_log(ws, before) == [
        ("Build: build a todo app", ["src/App.tsx", "src/types.ts"]),
        ("Fix build errors (round 1)", ["src/App.tsx"]),
    ]


@needs_git
@pytest.mark.parametrize("human_imitation", [True, False])
async def test_an_edit_that_deletes_a_file(ws, fake_runtime, human_imitation):
    """Removing files is its own commit in both modes; the written files follow the mode."""
    from app.runtime import history

    await history.init_repo(ws)
    ws.write("src/App.tsx", "export default function App() { return <h1>Todo</h1> }\n")
    ws.write("src/Old.tsx", "export default function Old() { return null }\n")
    ws.write("src/Footer.tsx", "export default function Footer() { return null }\n")
    await history.commit(ws, "Start")
    before = len(await history.log_entries(ws))
    fakes = models(
        router=['{"intent": "edit"}'],
        architect=[
            json.dumps(
                {
                    "files": [
                        {"path": "src/App.tsx", "purpose": "purple header"},
                        {"path": "src/Footer.tsx", "purpose": "add a copyright line"},
                    ],
                    "delete": ["src/Old.tsx"],
                }
            )
        ],
        coder=[
            '<file path="src/App.tsx">export default function App() { return <h1 className="p">Todo</h1> }</file>',
            '<file path="src/Footer.tsx">export default function Footer() { return <p>(c)</p> }</file>',
        ],
        responder=["Done."],
    )
    await run(
        ws, "purple header, footer copyright, drop Old", fakes, human_imitation=human_imitation
    )
    commits = await commit_log(ws, before)
    assert commits[0] == ("Remove files that are no longer used", ["src/Old.tsx"])
    if human_imitation:
        assert commits[1:] == [
            ("Update App component: purple header", ["src/App.tsx"]),
            ("Update Footer component: add a copyright line", ["src/Footer.tsx"]),
        ]
    else:
        assert commits[1:] == [
            ("Edit: purple header, footer copyright, drop Old", ["src/App.tsx", "src/Footer.tsx"])
        ]


def test_request_commit_message_is_one_short_line():
    from app.runtime.history import request_commit_message

    assert request_commit_message("Edit", "  make it blue\nand bigger ") == "Edit: make it blue"
    assert request_commit_message("Build", "") == "Build: changes"
    long = request_commit_message("Build", "x" * 200)
    assert len(long) == 72 and long.endswith("...")


class FailingCoder(FakeListChatModel):
    """Writes the first file, then the model call fails (a timeout, a dropped connection)."""

    async def _astream(self, messages, *args, **kwargs):
        if "src/App.tsx" in str(messages[-1].content).rsplit("Now write", 1)[-1]:
            raise ConnectionError("model went away")
        async for chunk in super()._astream(messages, *args, **kwargs):
            yield chunk


@needs_git
async def test_files_written_before_a_failure_are_still_committed_when_off(ws, fake_runtime):
    from app.runtime import history

    await history.init_repo(ws)
    before = len(await history.log_entries(ws))
    fakes = new_app_with_a_fix()
    fakes["coder"] = FailingCoder(
        responses=['<file path="src/types.ts">export type Todo = { id: string };</file>']
    )
    with pytest.raises(ConnectionError):
        await run(ws, "build a todo app", fakes, human_imitation=False)
    assert await commit_log(ws, before) == [("Build: build a todo app", ["src/types.ts"])]


async def test_a_failed_file_stops_the_rest_of_its_level():
    import asyncio

    from app.agents.coder import write_level

    stopped = []

    async def fails():
        raise ConnectionError("model went away")

    async def slow():
        try:
            await asyncio.sleep(60)  # a long local-model generation
        except asyncio.CancelledError:
            stopped.append("slow")
            raise

    with pytest.raises(ConnectionError):
        await asyncio.wait_for(write_level([slow(), fails()]), 2)
    assert stopped == ["slow"]


async def test_a_cancelled_git_command_finishes_before_the_lock_is_released(ws, monkeypatch):
    import asyncio

    from app.runtime import history

    started = []
    real_exec = asyncio.create_subprocess_exec

    async def slow_git(*args, **kwargs):  # stands in for a git command that takes a while
        proc = await real_exec("sleep", "0.3", **kwargs)
        started.append(proc)
        return proc

    monkeypatch.setattr(history.asyncio, "create_subprocess_exec", slow_git)
    task = asyncio.create_task(history._git(ws, "add", "-A"))
    while not started:
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # It ran to the end (not killed mid-write, which would leave .git/index.lock behind).
    assert started[0].returncode == 0


async def test_a_cancelled_git_command_with_a_lot_of_output_still_exits(ws, monkeypatch):
    import asyncio

    from app.runtime import history

    started = []
    real_exec = asyncio.create_subprocess_exec

    async def chatty_git(*args, **kwargs):  # more output than a pipe holds (64 KB)
        proc = await real_exec("sh", "-c", "sleep 0.2; head -c 300000 /dev/zero", **kwargs)
        started.append(proc)
        return proc

    monkeypatch.setattr(history.asyncio, "create_subprocess_exec", chatty_git)
    task = asyncio.create_task(history._git(ws, "log"))
    while not started:
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
    assert started[0].returncode == 0


def test_a_project_without_its_app_file_counts_as_fresh(ws):
    assert project_is_fresh(ws)
    ws.write("src/App.tsx", "export default function App() { return null }")
    assert not project_is_fresh(ws)
    (ws.root / "src/App.tsx").unlink()
    assert project_is_fresh(ws)
