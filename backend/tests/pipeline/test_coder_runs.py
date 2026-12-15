"""The Coder inside a run: what each file's prompt lists, and how a failed file stops its level."""

import asyncio
import json

import pytest

from app.agents.coder import write_level
from tests.pipeline.fakes import PLAN, CapturingChat, models, run
from tests.support import APP_EDIT, APP_SOURCE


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


async def test_a_failed_file_stops_the_rest_of_its_level():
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


async def test_the_coder_edits_with_diffs_and_rewrites_a_file_when_one_fails(ws, fake_runtime):
    ws.write("src/App.tsx", APP_SOURCE)
    ws.write("src/Footer.tsx", "export function Footer() {\n  return <footer>old</footer>;\n}\n")
    bad_edit = APP_EDIT.replace("src/App.tsx", "src/Footer.tsx")  # SEARCH won't match Footer
    plan = {
        "files": [
            {"path": "src/App.tsx", "purpose": "purple header"},
            {"path": "src/Footer.tsx", "purpose": "new footer text"},
        ]
    }
    fakes = models(
        router=['{"intent": "edit"}'],
        architect=[json.dumps(plan)],
        coder=[
            APP_EDIT,
            bad_edit,
            '<file path="src/Footer.tsx">export function Footer() {\n  return <footer>new</footer>;\n}\n</file>',
        ],
        responder=["Done."],
    )
    _state, events = await run(ws, "purple header + footer", fakes)
    assert ws.read("src/App.tsx") == APP_SOURCE.replace('"text-xl"', '"text-xl text-purple-600"')
    assert "new" in ws.read("src/Footer.tsx")
    assert any(e["type"] == "status" and "didn't apply" in e["message"] for e in events)
    assert any(e["type"] == "file_stream" for e in events)
