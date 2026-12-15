"""Chat WebSocket. Runs the agent graph and broadcasts its events to every connected client
of the project, so reloading the page re-attaches to a build that is still running."""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session, col, select

from .. import preferences, project_context
from ..agents.graph import run_build
from ..db import engine, load_runtime_settings
from ..logging_setup import current_project, current_run
from ..models import Message, Project
from .projects import touch_project
from .run_log import RunLog

log = logging.getLogger(__name__)
router = APIRouter()


@dataclass
class ProjectRun:
    subscribers: set[WebSocket] = field(default_factory=set)
    task: asyncio.Task | None = None
    events: list[dict] = field(default_factory=list)  # non-token events of the current run
    partial_reply: str = ""
    human_imitation: bool = True  # the mode of the current (or last) run, read when it started
    run_id: str = ""  # the current (or last) run's id, in its log lines and its timeline

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def state_event(self) -> dict:
        """What a client that (re)connects during a run needs to catch up."""
        return {
            "type": "run_state",
            "running": True,
            "events": self.events,
            "partial_reply": self.partial_reply,
            "human_imitation": self.human_imitation,
            "run_id": self.run_id,
        }

    def record(self, event: dict) -> None:
        """Keep what a client that connects later needs: the reply so far and the timeline.
        Live-typing payloads (file bodies) go to clients but are not stored."""
        if event["type"] == "token":
            self.partial_reply += event["text"]
        elif event["type"] != "file_stream":
            self.events.append(
                {k: v for k, v in event.items() if k not in ("base", "content")}
                if event["type"] in ("file_start", "file_written")
                else event
            )

    async def broadcast(self, event: dict) -> None:
        dead = []
        for ws in self.subscribers:
            try:
                await ws.send_json(event)
            # A closed socket raises different errors depending on how and when it closed
            # (WebSocketDisconnect, RuntimeError, the server's own disconnect errors), and
            # one bad client must never stop the run or the other clients' events.
            except Exception as e:  # noqa: BLE001
                log.debug("dropping a subscriber: %s: %s", e.__class__.__name__, e)
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)


hub: dict[str, ProjectRun] = {}


def _history(session: Session, project_id: str) -> list[dict]:
    rows = session.exec(
        select(Message).where(Message.project_id == project_id).order_by(col(Message.id))
    ).all()
    return [{"role": m.role, "content": m.content} for m in rows]


def _read_mode(project_id: str) -> bool:
    """The project's human imitation setting; on if it cannot be read, so the run still goes."""
    try:
        return preferences.load(project_id).human_imitation
    # Broad on purpose: start_run calls this outside the run's own error handling, so any
    # error here would drop the user's message without a run or a "done" event.
    except Exception:
        log.exception("could not read the project's preferences; using human imitation on")
        return True


def start_run(project_id: str, run: ProjectRun, content: str) -> asyncio.Task:
    """Reset the run and read its mode before the task exists, so a client that connects
    while the task is starting gets this run's mode and events, not the previous run's.
    The mode is read once: toggling the setting during the run affects the next one.
    The run_started event opens the run's timeline, so the stored timeline keeps the run id."""
    run.partial_reply = ""
    run.human_imitation = _read_mode(project_id)
    run.run_id = uuid4().hex[:8]
    run.events = [
        {"type": "run_started", "run_id": run.run_id, "human_imitation": run.human_imitation}
    ]
    run.task = asyncio.create_task(_execute(project_id, run, content))
    return run.task


async def _execute(project_id: str, run: ProjectRun, content: str) -> None:
    history = _save_request(project_id, content)
    # Tag every log line of this run (and of its child tasks).
    current_project.set(project_id)
    current_run.set(run.run_id)
    runtime = load_runtime_settings()
    run_start = time.monotonic()
    models = ", ".join(f"{k[6:]}={v}" for k, v in runtime.items() if k.startswith("model."))
    log.info("run started: %r", content[:200])
    log.info("models: %s", models)
    log.info("human imitation: %s", "on" if run.human_imitation else "off")
    run_log = RunLog()

    async def emit(event: dict) -> None:
        run_log.event(event)
        run.record(event)
        await run.broadcast(event)

    await run.broadcast(run.events[0])
    reply, status = "", "ok"
    try:
        context = project_context.render(project_context.load(project_id))
        log.info("project context: %d chars", len(context))
        state = await run_build(
            project_id,
            content,
            history,
            emit,
            runtime,
            project_context=context,
            human_imitation=run.human_imitation,
        )
        reply = state.get("reply", "")
        project_context.record_run(project_id, content, state)
    except asyncio.CancelledError:
        status, reply = "cancelled", (run.partial_reply or "") + "\n\n_Stopped._"
        log.warning("run cancelled by user")
    # Any agent, model provider or tool can fail in its own way; whatever it is, the run must
    # end with a saved reply and a "done" event, or the chat stays stuck on "building".
    except Exception as e:
        log.exception("run failed")
        status, reply = "error", _failure_reply(e)
        await emit({"type": "error", "message": str(e)[:1000]})

    message = _save_reply(project_id, reply, run.events)
    log.info("run finished: %s in %.1fs", status, time.monotonic() - run_start)
    await run.broadcast(
        {"type": "done", "status": status, "message": message, "run_id": run.run_id}
    )


def _save_request(project_id: str, content: str) -> list[dict]:
    """Store the user's message; return the conversation before it, for the agents."""
    with Session(engine()) as session:
        history = _history(session, project_id)
        session.add(Message(project_id=project_id, role="user", content=content))
        session.commit()
    return history


def _failure_reply(error: Exception) -> str:
    """The chat reply for a run that failed: the error, and what to check when it is likely a
    model server that is down."""
    reply = f"Something went wrong: `{error.__class__.__name__}: {str(error)[:400]}`"
    if "connect" in f"{error.__class__.__name__} {error}".lower():
        reply += (
            "\n\nI couldn't reach the language model. Is your local LLM server "
            "(Ollama / LM Studio) running? Check the models in **Settings**."
        )
    return reply


def _save_reply(project_id: str, reply: str, events: list[dict]) -> dict:
    """Store the assistant's reply with the run's timeline; return it as the client sees it."""
    with Session(engine()) as session:
        msg = Message(project_id=project_id, role="assistant", content=reply, events=events)
        session.add(msg)
        session.commit()
        session.refresh(msg)
        payload = msg.model_dump(mode="json")  # before the next commit expires the object
        touch_project(session, project_id)
    return payload


@router.websocket("/ws/projects/{project_id}/chat")
async def chat_ws(ws: WebSocket, project_id: str):
    with Session(engine()) as session:
        if not session.get(Project, project_id):
            await ws.close(code=4404)
            return
    await ws.accept()
    run = hub.setdefault(project_id, ProjectRun())
    run.subscribers.add(ws)
    if run.running:
        await ws.send_json(run.state_event())
    try:
        while True:
            data = await ws.receive_json()
            if data.get("type") == "message":
                content = str(data.get("content", "")).strip()
                if not content:
                    continue
                if run.running:
                    await ws.send_json({"type": "error", "message": "A build is already running."})
                    continue
                start_run(project_id, run, content)
            elif data.get("type") == "stop" and run.task and run.running:
                run.task.cancel()
    except WebSocketDisconnect:
        pass
    finally:
        run.subscribers.discard(ws)
