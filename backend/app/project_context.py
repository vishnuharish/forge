"""Project memory across chat turns: the product spec and the changes made since.

A new app's spec (from the Planner) is saved when its run ends; each edit that changes files
adds its request to `changes`. On every run the agents get this as `project_context`, so an
edit like "use mock data on the dashboard" is written for *this* app (a banking app gets
accounts and transactions, not to-do items).
"""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from .db import engine
from .models import Message, ProjectSpec

log = logging.getLogger(__name__)

MAX_SPEC_CHARS = 6000
MAX_CHANGES = 12  # most recent change requests given to the agents
MAX_REQUEST_CHARS = 300


def _backfill_spec(session: Session, project_id: str) -> str:
    """Projects built before specs were stored: recover the spec from the Planner's event."""
    rows = session.exec(
        select(Message)
        .where(Message.project_id == project_id, Message.role == "assistant")
        .order_by(col(Message.id).desc())
    ).all()
    for msg in rows:  # newest first: a later "new app" rebuild replaces the old spec
        for ev in msg.events or []:
            if ev.get("type") == "agent_end" and ev.get("agent") == "planner" and ev.get("content"):
                return ev["content"]
    return ""


def load(project_id: str) -> ProjectSpec:
    """The project's stored context; created (and backfilled) on first use."""
    with Session(engine()) as session:
        row = session.get(ProjectSpec, project_id)
        if row is None:
            row = ProjectSpec(project_id=project_id, spec=_backfill_spec(session, project_id))
            session.add(row)
            session.commit()
            session.refresh(row)
            if row.spec:
                log.info("recovered the product spec from chat history (%d chars)", len(row.spec))
        session.expunge(row)
        return row


def render(row: ProjectSpec | None) -> str:
    """The context block given to the agents ('' when nothing is stored yet)."""
    if row is None:
        return ""
    parts = []
    if row.spec.strip():
        spec = row.spec.strip()
        if len(spec) > MAX_SPEC_CHARS:
            spec = spec[:MAX_SPEC_CHARS] + "\n…(spec truncated)"
        parts.append(f"Product spec (what this app is):\n{spec}")
    if row.changes:
        lines = [f"- {c['request'][:MAX_REQUEST_CHARS]}" for c in row.changes[-MAX_CHANGES:]]
        parts.append("Changes the user asked for since, oldest first:\n" + "\n".join(lines))
    return "\n\n".join(parts)


def record_run(project_id: str, request: str, state: Mapping[str, Any]) -> None:
    """After a run: store a new app's spec, or add an edit's request to the change list."""
    intent = state.get("intent")
    with Session(engine()) as session:
        row = session.get(ProjectSpec, project_id) or ProjectSpec(project_id=project_id)
        if intent == "new_app" and state.get("spec"):
            row.spec, row.changes = state["spec"], []  # a rebuild starts a fresh history
        elif intent == "edit" and state.get("written_files"):
            row.changes = [
                *row.changes,
                {  # a new list, so SQLAlchemy sees the change
                    "request": request,
                    "files": state["written_files"],
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                },
            ]
        else:
            return  # questions, and edits that changed nothing, aren't recorded
        row.updated_at = datetime.now(UTC)
        session.add(row)
        session.commit()
    log.info("project context updated (%s)", "new spec" if intent == "new_app" else "change added")


def delete(session: Session, project_id: str) -> None:
    """Remove the project's context as part of deleting the project (caller commits)."""
    row = session.get(ProjectSpec, project_id)
    if row:
        session.delete(row)
