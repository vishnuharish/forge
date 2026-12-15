"""Project memory: the spec and change history survive between chat turns."""

from uuid import uuid4

import pytest
from sqlmodel import Session

from app import project_context
from app.db import engine, init_db
from app.models import Message, Project, ProjectSpec

SPEC = "# Banking app\n- Login\n- Dashboard with balance and transactions"


@pytest.fixture
def project_id():
    init_db()
    pid = uuid4().hex[:12]
    with Session(engine()) as s:
        s.add(Project(id=pid, name="Bank"))
        s.commit()
    return pid


def test_render_is_empty_without_context():
    assert project_context.render(None) == ""
    assert project_context.render(ProjectSpec(project_id="x")) == ""


def test_new_app_spec_then_edits_are_remembered(project_id):
    project_context.record_run(project_id, "build a bank", {"intent": "new_app", "spec": SPEC})
    project_context.record_run(
        project_id,
        "use mock data on the dashboard",
        {"intent": "edit", "written_files": ["src/mockData.ts"]},
    )
    # Not recorded: questions, and edits that changed no files.
    project_context.record_run(project_id, "how is login done?", {"intent": "question"})
    project_context.record_run(
        project_id, "build it again", {"intent": "edit", "written_files": []}
    )

    row = project_context.load(project_id)
    assert row.spec == SPEC
    assert [c["request"] for c in row.changes] == ["use mock data on the dashboard"]
    assert row.changes[0]["files"] == ["src/mockData.ts"]

    text = project_context.render(row)
    assert "Dashboard with balance and transactions" in text
    assert "- use mock data on the dashboard" in text


def test_rebuild_replaces_spec_and_clears_changes(project_id):
    project_context.record_run(project_id, "a", {"intent": "new_app", "spec": "old"})
    project_context.record_run(project_id, "b", {"intent": "edit", "written_files": ["src/A.tsx"]})
    project_context.record_run(project_id, "c", {"intent": "new_app", "spec": "new"})
    row = project_context.load(project_id)
    assert (row.spec, row.changes) == ("new", [])


def test_spec_is_recovered_from_chat_history(project_id):
    """Projects built before specs were stored get theirs from the Planner's saved event."""
    with Session(engine()) as s:
        s.add(
            Message(
                project_id=project_id,
                role="assistant",
                content="Built it",
                events=[
                    {"type": "agent_end", "agent": "router", "detail": "new app"},
                    {
                        "type": "agent_end",
                        "agent": "planner",
                        "detail": "Spec ready",
                        "content": SPEC,
                    },
                ],
            )
        )
        s.commit()
    assert project_context.load(project_id).spec == SPEC


def test_delete_removes_the_context(project_id):
    project_context.record_run(project_id, "a", {"intent": "new_app", "spec": "x"})
    with Session(engine()) as s:
        project_context.delete(s, project_id)
        s.commit()
        assert s.get(ProjectSpec, project_id) is None
