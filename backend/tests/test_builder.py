"""Build error parsing and the error report the Fixer reads."""

import pytest

from app.agents.fix_judging import judge_fix
from app.runtime.builder import format_errors, parse_tsc, parse_vite
from app.runtime.workspace import Workspace

TSC = """src/hooks/useAuth.ts(4,9): error TS2345: Argument of type '{ username: string; }' is not assignable to parameter of type 'Credentials'.
  Property 'password' is missing in type '{ username: string; }' but required in type 'Credentials'.
src/App.tsx(4,13): error TS17002: Expected corresponding JSX closing tag for 'p'.
Found 2 errors in 2 files.
"""


def test_parse_tsc_keeps_column_and_explanation():
    auth, app = parse_tsc(TSC)
    assert (auth.file, auth.line, auth.column) == ("src/hooks/useAuth.ts", 4, 9)
    assert "Property 'password' is missing" in auth.message
    assert (app.line, app.column) == (4, 13) and "Found" not in app.message


@pytest.fixture
def ws():
    w = Workspace("frames1")
    w.create_from_template()
    w.write(
        "src/hooks/useAuth.ts",
        'export function useAuth() {\n  const creds = { username: "a" };\n'
        "  // log in\n  login(creds);\n}\n",
    )
    w.write(
        "src/App.tsx",
        "export default function App() {\n  return (\n    <div>\n"
        "      <p>Hello</div>\n    </div>\n  );\n}\n",
    )
    return w


def test_error_report_has_frames_and_puts_syntax_errors_first(ws):
    report = format_errors(ws, [e.to_dict() for e in parse_tsc(TSC)])
    assert report.index("### src/App.tsx") < report.index("### src/hooks/useAuth.ts")
    assert "This file has syntax errors" in report
    assert ">  4 |       <p>Hello</div>" not in report  # width is the widest number in the frame
    assert "> 4 |       <p>Hello</div>" in report
    caret = report.split("> 4 |       <p>Hello</div>\n")[1].split("\n")[0]
    assert caret == "  " + " " + " | " + " " * 12 + "^"  # under column 13
    assert "Property 'password' is missing" in report


def err(file, message):
    return {"file": file, "line": 1, "column": 1, "message": message}


def test_judging_a_fix_round():
    type_err = err("src/App.tsx", "TS2322: Type 'string' is not assignable to type 'number'.")
    syntax = err("src/App.tsx", "TS1005: ')' expected.")
    other = err("src/Card.tsx", "TS2304: Cannot find name 'x'.")
    assert judge_fix([type_err], []) == "fixed"
    assert judge_fix([type_err], [dict(type_err, line=9)]) == "same"  # moved, not fixed
    assert judge_fix([type_err], [syntax]) == "worse"  # broke the syntax
    assert judge_fix([type_err], [type_err, other]) == "worse"  # broke another file
    assert judge_fix([syntax], [type_err, other]) == "better"  # syntax fixed, type check now runs
    assert judge_fix([type_err, other], [other]) == "better"
    assert judge_fix([err("", "vite failed")], [err("", "vite failed")]) == "same"


def test_only_the_first_errors_get_frames(ws):
    errors = [
        {
            "file": "src/App.tsx",
            "line": n,
            "column": 1,
            "message": f"TS2304: Cannot find name 'x{n}'.",
        }
        for n in range(1, 8)
    ]
    report = format_errors(ws, errors, frames=2)
    assert report.count("```") == 4  # two frames, each opened and closed
    assert "Cannot find name 'x7'" in report


def test_tsc_errors_give_file_line_and_code():
    out = (
        "src/App.tsx(12,5): error TS2322: Type 'string' is not assignable to type 'number'.\n"
        "Found 1 error."
    )
    [e] = parse_tsc(out)
    assert (e.file, e.line) == ("src/App.tsx", 12)
    assert "TS2322" in e.message


def test_a_vite_error_gives_its_file_and_line():
    out = 'error during build:\n[vite]: Rollup failed to resolve import "x" from "src/App.tsx:3:1".'
    [e] = parse_vite(out)
    assert e.file == "src/App.tsx" and e.line == 3
