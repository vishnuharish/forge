"""The whole pipeline with fake models: which agents run for each kind of request, and what they see."""

import json

import pytest

from app.agents.router import project_is_fresh
from app.runtime.builder import BuildError
from tests.pipeline.fakes import PLAN, CapturingChat, models, run


async def test_a_new_app_goes_through_every_agent(ws, fake_runtime):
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


async def test_an_edit_skips_the_planner(ws, fake_runtime):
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


async def test_a_question_goes_straight_to_the_responder(ws, fake_runtime):
    ws.write("src/App.tsx", "export default function App() { return <h1>Todo</h1> }\n")
    fakes = models(router=['{"intent": "question"}'], responder=["It uses React state."])
    state, events = await run(ws, "how does state work?", fakes)
    assert state["intent"] == "question"
    assert [e["agent"] for e in events if e["type"] == "agent_start"] == ["router", "responder"]


async def test_an_edit_with_nothing_to_change_still_checks_the_build(ws, fake_runtime):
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
    await run(ws, "use mock data on the dashboard", fakes, project_context=context)
    prompt = coder.prompts[0]
    assert "Banking app with accounts and transactions" in prompt
    assert "use mock data on the dashboard" in prompt
    assert "export interface Account" in prompt  # the shared types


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


def test_a_project_without_its_app_file_counts_as_fresh(ws):
    assert project_is_fresh(ws)
    ws.write("src/App.tsx", "export default function App() { return null }")
    assert not project_is_fresh(ws)
    (ws.root / "src/App.tsx").unlink()
    assert project_is_fresh(ws)
