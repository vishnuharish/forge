"""The chat WebSocket: starting a run, streaming its events, busy, stop and reconnect."""

import asyncio
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select
from starlette.websockets import WebSocketDisconnect

from app.api import chat
from app.db import engine, init_db
from app.models import Message, Project


@pytest.fixture
def project_id():
    init_db()
    pid = uuid4().hex[:12]
    with Session(engine()) as s:
        s.add(Project(id=pid, name="Bank"))
        s.commit()
    return pid


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(chat, "hub", {})  # no runs left over from another test
    init_db()
    app = FastAPI()
    app.include_router(chat.router)
    with TestClient(app) as c:
        yield c


def fake_build(*, hold: bool = False):
    """A build that says hello, or (hold) keeps running until it is stopped."""

    async def run_build(project_id, message, history, emit, runtime, **kwargs):
        await emit({"type": "agent_start", "agent": "responder", "label": "Answering"})
        await emit({"type": "token", "agent": "responder", "text": "Hello"})
        if hold:
            await asyncio.sleep(30)
        return {"intent": "question", "reply": "Hello"}

    return run_build


def receive_until(ws, kind):
    """Every event up to and including the first of type `kind`."""
    events = []
    while not events or events[-1]["type"] != kind:
        events.append(ws.receive_json())
    return events


def chat_url(project_id):
    return f"/ws/projects/{project_id}/chat"


def test_an_unknown_project_is_refused(client):
    with (
        pytest.raises(WebSocketDisconnect) as refused,
        client.websocket_connect(chat_url("nope")) as ws,
    ):
        ws.receive_json()
    assert refused.value.code == 4404


def test_a_message_runs_the_agents_and_streams_their_events(client, project_id, monkeypatch):
    monkeypatch.setattr(chat, "run_build", fake_build())
    with client.websocket_connect(chat_url(project_id)) as ws:
        ws.send_json({"type": "message", "content": "  hi  "})
        events = receive_until(ws, "done")
    assert [e["type"] for e in events] == ["run_started", "agent_start", "token", "done"]
    assert events[-1]["status"] == "ok"
    assert events[-1]["message"]["content"] == "Hello"
    with Session(engine()) as s:
        saved = s.exec(select(Message).where(Message.project_id == project_id)).all()
    assert [(m.role, m.content) for m in saved] == [("user", "hi"), ("assistant", "Hello")]
    # The timeline is stored with the reply, without the streamed tokens, and opens with the
    # run's id, the one the run started and finished with.
    assert [e["type"] for e in saved[1].events] == ["run_started", "agent_start"]
    run_id = events[0]["run_id"]
    assert saved[1].events[0]["run_id"] == run_id and events[-1]["run_id"] == run_id


def test_an_empty_message_is_ignored(client, project_id, monkeypatch):
    monkeypatch.setattr(chat, "run_build", fake_build())
    with client.websocket_connect(chat_url(project_id)) as ws:
        ws.send_json({"type": "message", "content": "   "})
        ws.send_json({"type": "message", "content": "hi"})
        assert ws.receive_json()["type"] == "run_started"  # only the second one started a run


def test_a_second_message_during_a_build_is_refused(client, project_id, monkeypatch):
    monkeypatch.setattr(chat, "run_build", fake_build(hold=True))
    with client.websocket_connect(chat_url(project_id)) as ws:
        ws.send_json({"type": "message", "content": "build a bank"})
        receive_until(ws, "token")
        ws.send_json({"type": "message", "content": "and a shop"})
        assert ws.receive_json() == {"type": "error", "message": "A build is already running."}
        ws.send_json({"type": "stop"})
        receive_until(ws, "done")


def test_stop_cancels_the_build_and_keeps_the_partial_reply(client, project_id, monkeypatch):
    monkeypatch.setattr(chat, "run_build", fake_build(hold=True))
    with client.websocket_connect(chat_url(project_id)) as ws:
        ws.send_json({"type": "message", "content": "build a bank"})
        receive_until(ws, "token")
        ws.send_json({"type": "stop"})
        done = receive_until(ws, "done")[-1]
    assert done["status"] == "cancelled"
    assert done["message"]["content"] == "Hello\n\n_Stopped._"


def test_a_failed_build_is_reported_in_the_chat(client, project_id, monkeypatch):
    async def broken(*args, **kwargs):
        raise ConnectionError("connection refused")

    monkeypatch.setattr(chat, "run_build", broken)
    with client.websocket_connect(chat_url(project_id)) as ws:
        ws.send_json({"type": "message", "content": "hi"})
        events = receive_until(ws, "done")
    assert {"type": "error", "message": "connection refused"} in events
    assert events[-1]["status"] == "error"
    assert "couldn't reach the language model" in events[-1]["message"]["content"]


def test_a_page_reloaded_during_a_build_catches_up(client, project_id, monkeypatch):
    monkeypatch.setattr(chat, "run_build", fake_build(hold=True))
    with client.websocket_connect(chat_url(project_id)) as first:
        first.send_json({"type": "message", "content": "build a bank"})
        receive_until(first, "token")
        with client.websocket_connect(chat_url(project_id)) as second:
            state = second.receive_json()
            assert state["type"] == "run_state" and state["running"] is True
            assert state["partial_reply"] == "Hello"
            assert [e["type"] for e in state["events"]] == ["run_started", "agent_start"]
            second.send_json({"type": "stop"})
            # Both pages see the run end.
            assert receive_until(second, "done")[-1]["status"] == "cancelled"
        assert receive_until(first, "done")[-1]["status"] == "cancelled"
