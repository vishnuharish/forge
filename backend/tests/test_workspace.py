import pytest

from app.runtime.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws():
    w = Workspace("proj1")
    w.create_from_template()
    return w


def test_a_new_project_is_a_copy_of_the_template_without_node_modules(ws):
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
def test_package_files_cannot_be_written(ws, path):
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
