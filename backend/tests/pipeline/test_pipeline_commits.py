"""The git commits a run makes in each human imitation mode."""

import json

import pytest

from app.runtime import history
from app.runtime.builder import BuildError
from tests.pipeline.fakes import FailingCoder, commit_log, models, run
from tests.support import needs_git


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


@needs_git
async def test_files_written_before_a_failure_are_still_committed_when_off(ws, fake_runtime):
    await history.init_repo(ws)
    before = len(await history.log_entries(ws))
    fakes = new_app_with_a_fix()
    fakes["coder"] = FailingCoder(
        responses=['<file path="src/types.ts">export type Todo = { id: string };</file>']
    )
    with pytest.raises(ConnectionError):
        await run(ws, "build a todo app", fakes, human_imitation=False)
    assert await commit_log(ws, before) == [("Build: build a todo app", ["src/types.ts"])]
