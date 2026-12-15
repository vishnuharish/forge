"""The project API: create, list, open, files, history, spec and preview."""

import shutil

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import project_context
from app.api import projects
from app.db import engine, init_db
from app.models import Message
from app.runtime.preview import PreviewServer
from app.runtime.workspace import Workspace

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


class FakePreviews:
    """Stands in for the dev server manager: no npm, no ports."""

    def __init__(self):
        self.started: list[str] = []

    def get(self, project_id):
        return PreviewServer(project_id)

    def start(self, project_id):
        # Recorded when called, not when the returned coroutine runs: a new project only
        # schedules the start in the background.
        self.started.append(project_id)
        return self._running(project_id)

    async def _running(self, project_id):
        return PreviewServer(project_id, port=5200, status="running")

    async def stop(self, project_id):
        return PreviewServer(project_id)


@pytest.fixture
def previews(monkeypatch):
    fake = FakePreviews()
    monkeypatch.setattr(projects, "preview_manager", fake)
    return fake


@pytest.fixture
def client(previews):
    init_db()
    app = FastAPI()
    app.include_router(projects.router)
    return TestClient(app)


@pytest.fixture
def project(client):
    r = client.post("/api/projects", json={"prompt": "A banking app, with accounts & loans!"})
    assert r.status_code == 200
    return r.json()


@needs_git
def test_a_new_project_is_named_from_the_prompt_and_starts_from_the_template(
    client, project, previews
):
    assert project["name"] == "A banking app with accounts loans"
    assert project["description"] == "A banking app, with accounts & loans!"
    files = client.get(f"/api/projects/{project['id']}/files").json()["files"]
    assert "src/App.tsx" in files and "package.json" in files
    history = client.get(f"/api/projects/{project['id']}/history").json()["commits"]
    assert [c["message"] for c in history] == ["Initial commit from template"]


@needs_git
def test_the_dev_server_warms_up_while_the_agents_plan(project, previews):
    assert previews.started == [project["id"]]


@needs_git
def test_an_explicit_name_wins_and_an_empty_prompt_is_untitled(client):
    assert client.post("/api/projects", json={"name": "Bank"}).json()["name"] == "Bank"
    assert client.post("/api/projects", json={}).json()["name"] == "Untitled app"


@needs_git
def test_projects_are_listed_most_recent_first(client, project):
    newer = client.post("/api/projects", json={"name": "Newer"}).json()
    ids = [p["id"] for p in client.get("/api/projects").json()]
    assert ids == [newer["id"], project["id"]]


@needs_git
def test_a_project_opens_with_its_conversation_in_order(client, project):
    with Session(engine()) as s:
        s.add(Message(project_id=project["id"], role="user", content="build it"))
        s.add(Message(project_id=project["id"], role="assistant", content="done"))
        s.commit()
    body = client.get(f"/api/projects/{project['id']}").json()
    assert body["project"]["id"] == project["id"]
    assert [m["content"] for m in body["messages"]] == ["build it", "done"]


def test_an_unknown_project_is_404_everywhere(client):
    for method, path in [
        ("get", "/api/projects/nope"),
        ("get", "/api/projects/nope/files"),
        ("get", "/api/projects/nope/file?path=src/App.tsx"),
        ("get", "/api/projects/nope/history"),
        ("get", "/api/projects/nope/spec"),
        ("post", "/api/projects/nope/preview/start"),
        ("delete", "/api/projects/nope"),
    ]:
        assert getattr(client, method)(path).status_code == 404, path


@needs_git
def test_a_file_can_be_read(client, project):
    r = client.get(f"/api/projects/{project['id']}/file", params={"path": "src/App.tsx"})
    assert r.status_code == 200
    assert r.json()["path"] == "src/App.tsx" and "export default" in r.json()["content"]


@needs_git
def test_a_missing_file_is_404_and_a_path_outside_the_project_is_400(client, project):
    file_url = f"/api/projects/{project['id']}/file"
    assert client.get(file_url, params={"path": "src/Nope.tsx"}).status_code == 404
    assert client.get(file_url, params={"path": "src"}).status_code == 404
    assert client.get(file_url, params={"path": "../../etc/passwd"}).status_code == 400
    r = client.put(file_url, json={"path": "../outside.ts", "content": "x"})
    assert r.status_code == 400


@needs_git
def test_a_hand_edit_is_saved_and_committed(client, project):
    r = client.put(
        f"/api/projects/{project['id']}/file",
        json={"path": "src/App.tsx", "content": "export default function App() { return null }\n"},
    )
    assert r.status_code == 200
    assert "return null" in Workspace(project["id"]).read("src/App.tsx")
    history = client.get(f"/api/projects/{project['id']}/history").json()["commits"]
    assert history[0]["message"] == "Edit App.tsx by hand"
    assert history[0]["files"] == ["src/App.tsx"]


@needs_git
def test_the_spec_shows_what_the_agents_know(client, project):
    assert client.get(f"/api/projects/{project['id']}/spec").json()["spec"] == ""
    project_context.record_run(
        project["id"], "a bank", {"intent": "new_app", "spec": "Accounts and loans."}
    )
    body = client.get(f"/api/projects/{project['id']}/spec").json()
    assert body["spec"] == "Accounts and loans." and body["changes"] == []


@needs_git
def test_the_preview_can_be_started_checked_and_stopped(client, project):
    pid = project["id"]
    started = client.post(f"/api/projects/{pid}/preview/start").json()
    assert started == {
        "status": "running",
        "url": "http://localhost:5200/",
        "port": 5200,
        "error": "",
    }
    assert client.get(f"/api/projects/{pid}/preview").json()["status"] == "stopped"
    assert client.post(f"/api/projects/{pid}/preview/stop").json()["status"] == "stopped"


@needs_git
def test_deleting_a_project_removes_its_files(client, project):
    assert client.delete(f"/api/projects/{project['id']}").json() == {"ok": True}
    assert not Workspace(project["id"]).exists()
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
