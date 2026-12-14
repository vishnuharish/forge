"""Chat WebSocket. Runs the agent graph and broadcasts its events to every connected client
of the project, so reloading the page re-attaches to a build that is still running."""

import asyncio
import logging
import time
from dataclasses import dataclass, field

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session, select

from ..agents.graph import run_build
from ..db import engine, load_runtime_settings
from ..logging_setup import current_project
from .. import project_context
from ..models import Message, Project
from .projects import touch_project

log = logging.getLogger(__name__)
agent_log = logging.getLogger("forge.agents")
router = APIRouter()


@dataclass
class ProjectRun:
    subscribers: set[WebSocket] = field(default_factory=set)
    task: asyncio.Task | None = None
    events: list[dict] = field(default_factory=list)  # non-token events of the current run
    partial_reply: str = ""

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    async def broadcast(self, event: dict) -> None:
        dead = []
        for ws in self.subscribers:
            try:
                await ws.send_json(event)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)


hub: dict[str, ProjectRun] = {}


def _history(session: Session, project_id: str) -> list[dict]:
    rows = session.exec(
        select(Message).where(Message.project_id == project_id).order_by(Message.id)
    ).all()
    return [{"role": m.role, "content": m.content} for m in rows]


async def _execute(project_id: str, run: ProjectRun, content: str) -> None:
    with Session(engine()) as session:
        history = _history(session, project_id)
        session.add(Message(project_id=project_id, role="user", content=content))
        session.commit()

    run.events, run.partial_reply = [], ""
    current_project.set(project_id)  # tags every log line of this run (and its child tasks)
    runtime = load_runtime_settings()
    run_start = time.monotonic()
    agent_started: dict[str, float] = {}
    models = ", ".join(f"{k[6:]}={v}" for k, v in runtime.items() if k.startswith("model."))
    log.info("run started: %r", content[:200])
    log.info("models: %s", models)

    def log_event(event: dict) -> None:
        kind, agent = event["type"], event.get("agent", "")
        if kind == "agent_start":
            agent_started[agent] = time.monotonic()
            agent_log.info("%s: started - %s", agent, event.get("label", ""))
        elif kind == "agent_end":
            took = time.monotonic() - agent_started.pop(agent, time.monotonic())
            agent_log.info("%s: finished in %.1fs - %s", agent, took, event.get("detail", ""))
            if agent == "architect" and event.get("files"):
                for f in event["files"]:
                    agent_log.info("  planned: %s", f.get("path", f) if isinstance(f, dict) else f)
        elif kind == "file_written":
            agent_log.info("%s: wrote %s (%s lines)", agent, event.get("path"), event.get("lines"))
        elif kind == "build":
            if event.get("status") == "ok":
                agent_log.info("build: OK")
            else:
                errors = event.get("errors", [])
                agent_log.warning("build: %d error(s)", len(errors))
                for e in errors:
                    agent_log.warning("  %s:%s %s", e.get("file") or "?", e.get("line") or "?",
                                      str(e.get("message", "")).split("\n")[0][:300])
        elif kind == "status":
            agent_log.info("%s: %s", agent, event.get("message"))
        elif kind == "file_deleted":
            agent_log.info("deleted %s", event.get("path"))
        elif kind == "warning":
            agent_log.warning("%s", event.get("message"))
        elif kind == "error":
            agent_log.error("%s", event.get("message"))
        elif kind not in ("token", "progress", "file_stream", "file_start"):
            agent_log.debug("event %s", {k: v for k, v in event.items() if k != "content"})

    async def emit(event: dict) -> None:
        log_event(event)
        if event["type"] == "token":
            run.partial_reply += event["text"]
        elif event["type"] != "file_stream":
            # Live-typing payloads (file bodies) go to clients but are not stored in history.
            run.events.append({k: v for k, v in event.items() if k not in ("base", "content")}
                              if event["type"] in ("file_start", "file_written") else event)
        await run.broadcast(event)

    await run.broadcast({"type": "run_started"})
    reply, status = "", "ok"
    try:
        context = project_context.render(project_context.load(project_id))
        log.info("project context: %d chars", len(context))
        state = await run_build(project_id, content, history, emit, runtime,
                                project_context=context)
        reply = state.get("reply", "")
        project_context.record_run(project_id, content, state)
    except asyncio.CancelledError:
        status, reply = "cancelled", (run.partial_reply or "") + "\n\n_Stopped._"
        log.warning("run cancelled by user")
    except Exception as e:  # noqa: BLE001
        log.exception("run failed")
        status = "error"
        reply = f"Something went wrong: `{e.__class__.__name__}: {str(e)[:400]}`"
        if "connect" in f"{e.__class__.__name__} {e}".lower():
            reply += ("\n\nI couldn't reach the language model. Is your local LLM server "
                      "(Ollama / LM Studio) running? Check the models in **Settings**.")
        await emit({"type": "error", "message": str(e)[:1000]})

    with Session(engine()) as session:
        msg = Message(project_id=project_id, role="assistant", content=reply, events=run.events)
        session.add(msg)
        session.commit()
        session.refresh(msg)
        payload = msg.model_dump(mode="json")  # before the next commit expires the object
        touch_project(session, project_id)
    log.info("run finished: %s in %.1fs", status, time.monotonic() - run_start)
    await run.broadcast({"type": "done", "status": status, "message": payload})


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
        await ws.send_json({"type": "run_state", "running": True, "events": run.events,
                            "partial_reply": run.partial_reply})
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
                run.task = asyncio.create_task(_execute(project_id, run, content))
            elif data.get("type") == "stop" and run.running:
                run.task.cancel()
    except WebSocketDisconnect:
        pass
    finally:
        run.subscribers.discard(ws)
