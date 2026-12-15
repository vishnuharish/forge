import json
import shutil

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.agents.live import LiveStreamer
from app.llm.parsing import EditError, apply_edits, current_block, parse_edits, partial_file_body
from app.runtime import history
from app.runtime.workspace import Workspace

SRC = 'import { useState } from "react";\n\nexport default function App() {\n  return <h1 className="text-xl">Todo</h1>;\n}\n'

EDIT = """<edit path="src/App.tsx">
<<<<<<< SEARCH
  return <h1 className="text-xl">Todo</h1>;
=======
  return <h1 className="text-xl text-purple-600">Todo</h1>;
>>>>>>> REPLACE
</edit>"""


def test_parse_and_apply_edit():
    blocks = parse_edits(EDIT)["src/App.tsx"]
    assert len(blocks) == 1 and blocks[0].complete
    assert "text-purple-600" in apply_edits(SRC, blocks)


def test_apply_edit_ignores_indentation_drift():
    edit = EDIT.replace("  return <h1", "    return <h1")  # model mis-indented SEARCH
    out = apply_edits(SRC, parse_edits(edit)["src/App.tsx"])
    assert "text-purple-600" in out and out.count("return") == 1


def test_apply_edit_missing_search_raises():
    with pytest.raises(EditError):
        apply_edits(SRC, parse_edits(EDIT.replace("Todo</h1>;\n=", "Nope</h1>;\n="))["src/App.tsx"])


def test_partial_edit_is_applied_leniently_while_streaming():
    partial = EDIT[: EDIT.index("purple") + 6]  # REPLACE half-written
    [block] = parse_edits(partial)["src/App.tsx"]
    assert not block.complete
    live = apply_edits(SRC, [block], lenient=True)
    assert 'className="text-xl text-purple' in live
    assert live.endswith("}\n")  # rest of the file stays intact


def test_multiple_blocks_in_order():
    edit = """<edit path="a.ts">
<<<<<<< SEARCH
one
=======
uno
>>>>>>> REPLACE
<<<<<<< SEARCH
three
=======
tres
>>>>>>> REPLACE
</edit>"""
    assert apply_edits("one\ntwo\nthree\n", parse_edits(edit)["a.ts"]) == "uno\ntwo\ntres\n"


def test_current_block_and_partial_body():
    text = '<file path="src/a.ts">\n```ts\nexport const a = 1;\nexport co'
    kind, path, body = current_block(text)
    assert (kind, path) == ("file", "src/a.ts")
    assert partial_file_body(body) == "export const a = 1;\nexport co"


async def test_live_streamer_emits_typing_events(tmp_path):
    ws = Workspace("live1")
    ws.create_from_template()
    ws.write("src/App.tsx", SRC)
    events = []

    async def emit(e):
        events.append(e)

    s = LiveStreamer(ws, emit, "coder")
    for i in range(20, len(EDIT) + 1, 20):
        await s(EDIT[:i])
    starts = [e for e in events if e["type"] == "file_start"]
    streams = [e for e in events if e["type"] == "file_stream"]
    assert len(starts) == 1 and starts[0]["base"] == SRC
    assert "text-purple-600" in streams[-1]["content"]


@pytest.mark.skipif(not shutil.which("git"), reason="git not installed")
async def test_history_commits():
    ws = Workspace("hist1")
    ws.create_from_template()
    await history.init_repo(ws)
    ws.write("src/components/TodoList.tsx", "export const x = 1;\n")
    msg = history.file_commit_message("src/components/TodoList.tsx", "list of todos", True)
    assert msg == "Add TodoList component"
    assert await history.commit(ws, msg, ["src/components/TodoList.tsx"])
    assert not await history.commit(ws, "nothing changed")
    log = await history.log_entries(ws)
    assert [c["message"] for c in log] == ["Add TodoList component", "Initial commit from template"]
    assert log[0]["files"] == ["src/components/TodoList.tsx"]
    assert ".git" not in " ".join(ws.list_files())


async def test_coder_uses_diffs_and_falls_back(monkeypatch):
    from app.agents import graph as graph_mod
    from app.agents import reviewer as reviewer_mod

    async def ok(_ws):
        return []

    async def noop(*_a, **_kw):
        return ""

    monkeypatch.setattr(reviewer_mod, "check_project", ok)
    monkeypatch.setattr(reviewer_mod.preview_manager, "ensure_installed", noop)
    monkeypatch.setattr(reviewer_mod.preview_manager, "add_dependencies", noop)

    ws = Workspace("diff1")
    ws.create_from_template()
    ws.write("src/App.tsx", SRC)
    ws.write("src/Footer.tsx", "export function Footer() {\n  return <footer>old</footer>;\n}\n")
    bad_edit = EDIT.replace("src/App.tsx", "src/Footer.tsx")  # SEARCH won't match Footer
    plan = {
        "files": [
            {"path": "src/App.tsx", "purpose": "purple header"},
            {"path": "src/Footer.tsx", "purpose": "new footer text"},
        ]
    }
    fakes = {
        "router": FakeListChatModel(responses=['{"intent": "edit"}']),
        "architect": FakeListChatModel(responses=[json.dumps(plan)]),
        "coder": FakeListChatModel(
            responses=[
                EDIT,
                bad_edit,
                '<file path="src/Footer.tsx">export function Footer() {\n  return <footer>new</footer>;\n}\n</file>',
            ]
        ),
        "responder": FakeListChatModel(responses=["Done."]),
    }
    events = []

    async def emit(e):
        events.append(e)

    await graph_mod.run_build("diff1", "purple header + footer", [], emit, {}, fakes)
    assert ws.read("src/App.tsx") == SRC.replace('"text-xl"', '"text-xl text-purple-600"')
    assert "new" in ws.read("src/Footer.tsx")
    assert any(e["type"] == "status" and "didn't apply" in e["message"] for e in events)
    assert any(e["type"] == "file_stream" for e in events)


# ---------------------------------------------------------------- edits must land in one clear place

DASH = (
    'import { useState } from "react";\nimport {\n  Card,\n} from "./Card";\n\n'
    "export default function Dashboard() {\n  return (\n    <div>\n      <div>Balance</div>\n"
    "      <div>Balance</div>\n    </div>\n  );\n}\n"
)


def block(search, replace):
    from app.llm.parsing import EditBlock

    return EditBlock(search, replace)


def test_ambiguous_search_is_refused():
    with pytest.raises(EditError, match="matches 2 places"):
        apply_edits(DASH, [block("      <div>Balance</div>", "      <div>Savings</div>")])


def test_search_inside_a_line_is_not_applied():
    # `<div>` alone would have turned `<div>Balance</div>` into `<section>Balance</div>`.
    out = apply_edits(DASH, [block("<div>", "<section>")])
    assert "    <section>\n" in out and "<section>Balance" not in out
    with pytest.raises(EditError, match="not found"):
        apply_edits(DASH, [block("<div>Bal", "<div>Sav")])


def test_empty_search_adds_imports_after_the_existing_ones():
    out = apply_edits(
        DASH, [block("", 'import { Bell } from "lucide-react";\nimport { useState } from "react";')]
    )
    lines = out.split("\n")
    assert lines[4] == 'import { Bell } from "lucide-react";'  # after the multi-line import
    assert out.count('import { useState } from "react";') == 1  # no duplicate
    assert out.rstrip().endswith("}")


def test_empty_search_with_code_is_refused():
    with pytest.raises(EditError, match="SEARCH is empty"):
        apply_edits(DASH, [block("", "export const x = 1;")])
