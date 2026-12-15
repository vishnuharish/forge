"""A run's human imitation mode: read once at start, passed to the agents, sent to clients."""

from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from app import preferences
from app.agents import graph as graph_mod
from app.agents.common import human_imitation
from app.api import chat
from app.db import engine, init_db
from app.models import Project


def test_human_imitation_defaults_to_on():
    assert human_imitation({}) is True
    assert human_imitation({"configurable": {}}) is True
    assert human_imitation({"configurable": {"human_imitation": False}}) is False


@pytest.mark.parametrize("mode", [True, False])
async def test_run_build_puts_the_mode_in_the_agents_config(monkeypatch, mode):
    seen = {}

    class Graph:
        async def ainvoke(self, state, config):
            seen["mode"] = human_imitation(config)
            return state

    monkeypatch.setattr(graph_mod, "get_graph", lambda: Graph())
    await graph_mod.run_build("p1", "hi", [], None, {}, human_imitation=mode)
    assert seen["mode"] is mode


class Client:
    """Stands in for a connected browser."""

    def __init__(self):
        self.sent: list[dict] = []

    async def send_json(self, event):
        self.sent.append(event)


@pytest.fixture
def project_id():
    init_db()
    pid = uuid4().hex[:12]
    with Session(engine()) as s:
        s.add(Project(id=pid, name="Bank"))
        s.commit()
    return pid


@pytest.mark.parametrize("saved", [True, False])
async def test_a_run_reads_the_setting_once_and_announces_it(monkeypatch, project_id, saved):
    with Session(engine()) as s:
        preferences.save(s, project_id, human_imitation=saved)
    run, client = chat.ProjectRun(), Client()
    run.subscribers.add(client)
    passed = {}

    async def fake_run_build(project_id, content, history, emit, runtime, **kw):
        passed.update(kw)
        # Flipping the toggle mid-run does not change this run.
        with Session(engine()) as s:
            preferences.save(s, project_id, human_imitation=not saved)
        await emit({"type": "status", "agent": "coder", "message": "working"})
        assert run.state_event()["human_imitation"] is saved  # a client reconnecting now
        return {"reply": "done", "intent": "question"}

    monkeypatch.setattr(chat, "run_build", fake_run_build)
    task = chat.start_run(project_id, run, "add a login page")
    # Before the task has even started, a reconnecting client gets this run's mode and id.
    started = {"type": "run_started", "run_id": run.run_id, "human_imitation": saved}
    assert run.state_event()["human_imitation"] is saved and run.events == [started]
    assert run.state_event()["run_id"] == run.run_id
    await task

    assert passed["human_imitation"] is saved
    assert client.sent[0] == started
    assert client.sent[-1]["type"] == "done" and client.sent[-1]["run_id"] == run.run_id
    assert run.human_imitation is saved
    # The next run picks up the new setting.
    await chat.start_run(project_id, run, "and a footer")
    assert passed["human_imitation"] is (not saved)


def test_run_state_carries_the_mode():
    run = chat.ProjectRun(
        events=[{"type": "agent_start"}], partial_reply="Hel", human_imitation=False, run_id="ab12"
    )
    assert run.state_event() == {
        "type": "run_state",
        "running": True,
        "events": [{"type": "agent_start"}],
        "partial_reply": "Hel",
        "human_imitation": False,
        "run_id": "ab12",
    }


async def test_start_run_clears_the_previous_runs_events(monkeypatch, project_id):
    run = chat.ProjectRun(events=[{"type": "old"}], partial_reply="old reply")

    async def fake_execute(*_):
        return None

    monkeypatch.setattr(chat, "_execute", fake_execute)
    await chat.start_run(project_id, run, "hi")
    assert [e["type"] for e in run.events] == ["run_started"] and run.partial_reply == ""


async def test_every_run_gets_a_new_id(monkeypatch, project_id):
    run = chat.ProjectRun()

    async def fake_execute(*_):
        return None

    monkeypatch.setattr(chat, "_execute", fake_execute)
    await chat.start_run(project_id, run, "hi")
    first = run.run_id
    await chat.start_run(project_id, run, "again")
    assert len(first) == 8 and run.run_id != first


def test_an_unreadable_setting_falls_back_to_on(monkeypatch):
    def broken(_):
        raise OperationalError("SELECT", {}, Exception("database is locked"))

    monkeypatch.setattr(chat.preferences, "load", broken)
    assert chat._read_mode("p1") is True
