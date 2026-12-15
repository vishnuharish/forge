import pytest

from app.agents.architect import order_files
from app.runtime.builder import parse_tsc, parse_vite
from app.runtime.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws():
    w = Workspace("proj1")
    w.create_from_template()
    return w


def test_template_copied(ws):
    files = ws.list_files()
    assert "src/App.tsx" in files and "package.json" in files
    assert not any(f.startswith("node_modules") for f in files)


@pytest.mark.parametrize(
    "bad",
    [
        "../evil.ts",
        "src/../../evil.ts",
        "/etc/passwd",
        "node_modules/x.js",
        "",
        "a\x00b",
    ],
)
def test_path_traversal_rejected(ws, bad):
    with pytest.raises(WorkspaceError):
        ws.write(bad, "x")


@pytest.mark.parametrize(
    "path",
    [
        "package.json",
        "package.json ",
        " package.json",
        "./package.json",
        "x\\..\\package-lock.json",
    ],
)
def test_protected_files(ws, path):
    before = ws.read("package.json")
    with pytest.raises(WorkspaceError):
        ws.write(path, "{}")
    assert ws.read("package.json") == before


def test_write_read_nested(ws):
    ws.write("src/components/Button.tsx", "export const B = 1;\n")
    assert ws.read("src/components/Button.tsx") == "export const B = 1;\n"
    assert "src/components/Button.tsx" in ws.source_files()
    assert '<file path="src/components/Button.tsx">' in ws.snapshot(["src/components/Button.tsx"])


def test_invalid_project_id():
    with pytest.raises(WorkspaceError):
        Workspace("../x")


def test_order_files_levels():
    plan = [
        {"path": "src/App.tsx", "purpose": "", "depends_on": ["src/List.tsx", "src/types.ts"]},
        {"path": "src/List.tsx", "purpose": "", "depends_on": ["src/types.ts", "src/existing.ts"]},
        {"path": "src/types.ts", "purpose": "", "depends_on": []},
        {"path": "src/util.ts", "purpose": "", "depends_on": []},
    ]
    levels = [[f["path"] for f in lvl] for lvl in order_files(plan)]
    assert levels == [["src/types.ts", "src/util.ts"], ["src/List.tsx"], ["src/App.tsx"]]


def test_order_files_cycle():
    plan = [
        {"path": "src/a.ts", "purpose": "", "depends_on": ["src/b.ts"]},
        {"path": "src/b.ts", "purpose": "", "depends_on": ["src/a.ts"]},
    ]
    assert sum(len(lvl) for lvl in order_files(plan)) == 2


def test_parse_tsc():
    out = (
        "src/App.tsx(12,5): error TS2322: Type 'string' is not assignable to type 'number'.\n"
        "Found 1 error."
    )
    [e] = parse_tsc(out)
    assert (e.file, e.line) == ("src/App.tsx", 12)
    assert "TS2322" in e.message


def test_parse_vite():
    out = 'error during build:\n[vite]: Rollup failed to resolve import "x" from "src/App.tsx:3:1".'
    [e] = parse_vite(out)
    assert e.file == "src/App.tsx" and e.line == 3


def test_port_free_answers_instantly():
    import socket
    import time

    from app.runtime.preview import _port_free

    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        port = srv.getsockname()[1]
        start = time.monotonic()
        assert not _port_free(port)  # a listener -> taken
    assert _port_free(port)  # closed -> free, without waiting on a connect
    assert time.monotonic() - start < 1
