"""The reviewer and fixer loop: automatic import fixes, fix rounds, undoing a fix that made things worse."""

import json

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.runtime import history
from app.runtime.builder import BuildError
from tests.pipeline.fakes import PLAN, CapturingChat, models, run


async def test_the_fix_loop_stops_after_the_last_round(ws, fake_runtime):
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


async def test_a_fix_round_that_works_ends_the_loop(ws, fake_runtime):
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
