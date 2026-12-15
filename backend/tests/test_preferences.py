"""Per-project preferences: the human imitation toggle and its API."""

from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import preferences
from app.api import projects
from app.db import engine, init_db
from app.models import Project, ProjectPreferences


@pytest.fixture
def client():
    init_db()
    app = FastAPI()  # just the projects routes: no lifespan, logging setup or preview servers
    app.include_router(projects.router)
    return TestClient(app)


@pytest.fixture
def project_id():
    init_db()
    pid = uuid4().hex[:12]
    with Session(engine()) as s:
        s.add(Project(id=pid, name="Bank"))
        s.commit()
    return pid


def test_human_imitation_is_on_by_default(client, project_id):
    r = client.get(f"/api/projects/{project_id}/preferences")
    assert r.status_code == 200
    assert r.json() == {"human_imitation": True}
    # Reading the defaults stores nothing.
    with Session(engine()) as s:
        assert s.get(ProjectPreferences, project_id) is None


def test_saved_setting_is_returned_and_can_be_switched_back(client, project_id):
    url = f"/api/projects/{project_id}/preferences"
    assert client.put(url, json={"human_imitation": False}).json() == {"human_imitation": False}
    assert client.get(url).json() == {"human_imitation": False}
    assert preferences.load(project_id).human_imitation is False

    client.put(url, json={"human_imitation": True})
    assert client.get(url).json() == {"human_imitation": True}


def test_settings_are_per_project(client, project_id):
    other = uuid4().hex[:12]
    with Session(engine()) as s:
        s.add(Project(id=other, name="Other"))
        s.commit()
    client.put(f"/api/projects/{project_id}/preferences", json={"human_imitation": False})
    assert client.get(f"/api/projects/{other}/preferences").json() == {"human_imitation": True}


def test_unknown_project_is_404(client):
    assert client.get("/api/projects/nope/preferences").status_code == 404
    assert (
        client.put("/api/projects/nope/preferences", json={"human_imitation": False}).status_code
        == 404
    )


def test_bad_body_is_rejected(client, project_id):
    url = f"/api/projects/{project_id}/preferences"
    assert client.put(url, json={}).status_code == 422
    assert client.put(url, json={"human_imitation": "maybe"}).status_code == 422


def test_preferences_are_deleted_with_the_project(client, project_id):
    client.put(f"/api/projects/{project_id}/preferences", json={"human_imitation": False})
    assert client.delete(f"/api/projects/{project_id}").json() == {"ok": True}
    with Session(engine()) as s:
        assert s.get(ProjectPreferences, project_id) is None
        assert s.get(Project, project_id) is None


def test_a_save_that_loses_the_insert_race_updates_instead(project_id, monkeypatch):
    """Two quick toggles on a project with no row: the second insert conflicts and retries."""
    with Session(engine()) as s:
        s.add(ProjectPreferences(project_id=project_id, human_imitation=True))  # the winner's row
        s.commit()
    with Session(engine()) as s:
        real_get = s.get
        calls = []

        def stale_get(model, key):  # the first read happened before the winner committed
            calls.append(key)
            return None if len(calls) == 1 else real_get(model, key)

        monkeypatch.setattr(s, "get", stale_get)
        row = preferences.save(s, project_id, human_imitation=False)
    assert len(calls) == 2  # the insert conflicted and the save retried
    assert row.human_imitation is False
    assert preferences.load(project_id).human_imitation is False


def test_a_save_racing_a_delete_leaves_nothing_behind(client, project_id, monkeypatch):
    """The project is gone by the time the row is written: 404, and no orphan row."""
    real_save = preferences.save

    def save_after_delete(session, pid, **kw):
        with Session(engine()) as other:
            other.delete(other.get(Project, pid))
            other.commit()
        return real_save(session, pid, **kw)

    monkeypatch.setattr(preferences, "save", save_after_delete)
    r = client.put(f"/api/projects/{project_id}/preferences", json={"human_imitation": False})
    assert r.status_code == 404
    with Session(engine()) as s:
        assert s.get(ProjectPreferences, project_id) is None


def test_delete_retries_when_a_save_lands_mid_delete(client, project_id):
    """Postgres rejects the first commit (a new preferences row points at the project); the
    delete removes that row too and succeeds."""
    from sqlalchemy.exc import IntegrityError

    from app.db import get_session

    class RaceSession(Session):
        commits = 0

        def commit(self):
            RaceSession.commits += 1
            if RaceSession.commits == 1:
                self.rollback()  # release SQLite's write lock, as the failed commit would
                with Session(engine()) as other:  # the save that slipped in
                    other.add(ProjectPreferences(project_id=project_id, human_imitation=False))
                    other.commit()
                raise IntegrityError("DELETE project", {}, Exception("fk violation"))
            super().commit()

    def race_session():
        with RaceSession(engine()) as s:
            yield s

    client.app.dependency_overrides[get_session] = race_session
    assert client.delete(f"/api/projects/{project_id}").json() == {"ok": True}
    assert RaceSession.commits == 2
    with Session(engine()) as s:
        assert s.get(ProjectPreferences, project_id) is None
        assert s.get(Project, project_id) is None


def test_a_delete_that_fails_keeps_the_projects_files(client, project_id):
    """Any other database error: the delete fails and the workspace is still there."""
    from sqlalchemy.exc import IntegrityError

    from app.db import get_session
    from app.runtime.workspace import Workspace

    ws = Workspace(project_id)
    ws.create_from_template()

    class FailingSession(Session):
        def commit(self):
            self.rollback()
            raise IntegrityError("DELETE project", {}, Exception("some other constraint"))

    def failing_session():
        with FailingSession(engine()) as s:
            yield s

    client.app.dependency_overrides[get_session] = failing_session
    with pytest.raises(IntegrityError):
        client.delete(f"/api/projects/{project_id}")
    assert ws.root.exists()
    with Session(engine()) as s:
        assert s.get(Project, project_id) is not None


def test_files_that_cannot_be_removed_do_not_fail_the_delete(client, project_id, monkeypatch):
    from app.runtime.workspace import Workspace

    def locked(self):
        raise PermissionError("file in use")

    monkeypatch.setattr(Workspace, "delete", locked)
    assert client.delete(f"/api/projects/{project_id}").json() == {"ok": True}
    with Session(engine()) as s:
        assert s.get(Project, project_id) is None
