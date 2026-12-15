import pytest

from app.agents.live import LiveStreamer
from app.llm.parsing import (
    EditBlock,
    EditError,
    apply_edits,
    current_block,
    parse_edits,
    partial_file_body,
)
from app.runtime.workspace import Workspace
from tests.support import APP_EDIT, APP_SOURCE


def test_parse_and_apply_edit():
    blocks = parse_edits(APP_EDIT)["src/App.tsx"]
    assert len(blocks) == 1 and blocks[0].complete
    assert "text-purple-600" in apply_edits(APP_SOURCE, blocks)


def test_apply_edit_ignores_indentation_drift():
    edit = APP_EDIT.replace("  return <h1", "    return <h1")  # model mis-indented SEARCH
    out = apply_edits(APP_SOURCE, parse_edits(edit)["src/App.tsx"])
    assert "text-purple-600" in out and out.count("return") == 1


def test_apply_edit_missing_search_raises():
    with pytest.raises(EditError):
        apply_edits(
            APP_SOURCE,
            parse_edits(APP_EDIT.replace("Todo</h1>;\n=", "Nope</h1>;\n="))["src/App.tsx"],
        )


def test_partial_edit_is_applied_leniently_while_streaming():
    partial = APP_EDIT[: APP_EDIT.index("purple") + 6]  # REPLACE half-written
    [block] = parse_edits(partial)["src/App.tsx"]
    assert not block.complete
    live = apply_edits(APP_SOURCE, [block], lenient=True)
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
    ws.write("src/App.tsx", APP_SOURCE)
    events = []

    async def emit(e):
        events.append(e)

    s = LiveStreamer(ws, emit, "coder")
    for i in range(20, len(APP_EDIT) + 1, 20):
        await s(APP_EDIT[:i])
    starts = [e for e in events if e["type"] == "file_start"]
    streams = [e for e in events if e["type"] == "file_stream"]
    assert len(starts) == 1 and starts[0]["base"] == APP_SOURCE
    assert "text-purple-600" in streams[-1]["content"]


# An edit must name one clear place in the file, or it is refused.

DASH = (
    'import { useState } from "react";\nimport {\n  Card,\n} from "./Card";\n\n'
    "export default function Dashboard() {\n  return (\n    <div>\n      <div>Balance</div>\n"
    "      <div>Balance</div>\n    </div>\n  );\n}\n"
)


def block(search, replace):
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
