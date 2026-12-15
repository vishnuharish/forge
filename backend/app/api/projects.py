import asyncio
import logging
import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from .. import preferences, project_context
from ..db import get_session
from ..models import Message, Project, ProjectPreferences
from ..runtime import history
from ..runtime.preview import preview_manager
from ..runtime.workspace import Workspace, WorkspaceError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/projects", tags=["projects"])
_background: set[asyncio.Task] = set()


class ProjectCreate(BaseModel):
    prompt: str = ""
    name: str = ""


class FileWrite(BaseModel):
    path: str
    content: str


class PreferencesUpdate(BaseModel):
    human_imitation: bool


def _name_from_prompt(prompt: str) -> str:
    words = re.sub(r"[^\w\s-]", "", prompt).split()
    name = " ".join(words[:6]) or "Untitled app"
    return name[:1].upper() + name[1:]


def _get_project(session: Session, project_id: str) -> Project:
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(404, "project not found")
    return project


# ---------- projects ----------


@router.get("")
def list_projects(session: Session = Depends(get_session)):
    return session.exec(select(Project).order_by(col(Project.updated_at).desc())).all()


@router.post("")
async def create_project(body: ProjectCreate, session: Session = Depends(get_session)):
    project = Project(
        name=body.name or _name_from_prompt(body.prompt), description=body.prompt[:500]
    )
    ws = Workspace(project.id)
    ws.create_from_template()
    await history.init_repo(ws)
    session.add(project)
    session.commit()
    session.refresh(project)
    # Warm up: npm install + dev server while the agents are planning.
    task = asyncio.create_task(preview_manager.start(project.id))
    _background.add(task)
    task.add_done_callback(_background.discard)
    return project


@router.get("/{project_id}")
def get_project(project_id: str, session: Session = Depends(get_session)):
    project = _get_project(session, project_id)
    messages = session.exec(
        select(Message).where(Message.project_id == project_id).order_by(col(Message.id))
    ).all()
    return {"project": project, "messages": messages}


def _delete_rows(session: Session, project: Project) -> None:
    """Delete the project and everything stored with it, in one transaction."""
    # Read once: after a rollback the instance is expired, and reading it again would query
    # a row another request may have deleted.
    project_id = project.id
    for attempt in range(2):
        session.exec(delete(Message).where(col(Message.project_id) == project_id))
        project_context.delete(session, project_id)
        preferences.delete(session, project_id)
        session.delete(project)
        try:
            session.commit()
            return
        except IntegrityError:
            session.rollback()
            # Retry only the known race: a preferences save landed between our delete and the
            # project's (Postgres checks the foreign key), so remove that row too.
            if attempt or session.get(ProjectPreferences, project_id) is None:
                raise
            project = _get_project(session, project_id)


@router.delete("/{project_id}")
async def delete_project(project_id: str, session: Session = Depends(get_session)):
    project = _get_project(session, project_id)
    await preview_manager.stop(project_id)
    _delete_rows(session, project)
    # Files go last, so a failed delete never leaves a project without its files. The project
    # is gone by now, so a file that cannot be removed (locked, or still being written) is
    # logged, not reported as a failed delete that could never be retried.
    try:
        Workspace(project_id).delete()
    except OSError:
        log.exception("project %s deleted, but some of its files could not be removed", project_id)
    return {"ok": True}


def touch_project(session: Session, project_id: str) -> None:
    """Move the project to the top of the list (it is sorted by last change)."""
    project = session.get(Project, project_id)
    if project:
        project.updated_at = datetime.now(UTC)
        session.add(project)
        session.commit()


# ---------- files and history ----------


@router.get("/{project_id}/files")
def list_files(project_id: str, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    return {"files": Workspace(project_id).list_files()}


@router.get("/{project_id}/file")
def read_file(project_id: str, path: str, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    try:
        return {"path": path, "content": Workspace(project_id).read(path)}
    except WorkspaceError as e:
        raise HTTPException(400, str(e)) from e
    except (FileNotFoundError, IsADirectoryError) as e:
        raise HTTPException(404, "file not found") from e


@router.put("/{project_id}/file")
async def write_file(project_id: str, body: FileWrite, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    ws = Workspace(project_id)
    try:
        ws.write(body.path, body.content)
    except WorkspaceError as e:
        raise HTTPException(400, str(e)) from e
    name = body.path.rsplit("/", 1)[-1]
    await history.commit(ws, f"Edit {name} by hand", [body.path])
    touch_project(session, project_id)
    return {"ok": True}


@router.get("/{project_id}/history")
async def get_history(project_id: str, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    return {"commits": await history.log_entries(Workspace(project_id))}


# ---------- what the agents know, and the human imitation setting ----------


@router.get("/{project_id}/spec")
def get_spec(project_id: str, session: Session = Depends(get_session)):
    """The product spec and change history the agents work from."""
    _get_project(session, project_id)
    row = project_context.load(project_id)
    return {"spec": row.spec, "changes": row.changes, "updated_at": row.updated_at}


@router.get("/{project_id}/preferences")
def get_preferences(project_id: str, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    return {"human_imitation": preferences.load(project_id).human_imitation}


@router.put("/{project_id}/preferences")
def put_preferences(
    project_id: str, body: PreferencesUpdate, session: Session = Depends(get_session)
):
    """Saved now; a build already running keeps the mode it started with."""
    _get_project(session, project_id)
    try:
        row = preferences.save(session, project_id, human_imitation=body.human_imitation)
    except IntegrityError as e:  # the project was deleted while we were saving
        raise HTTPException(404, "project not found") from e
    # SQLite does not enforce the foreign key: a save that landed just after a delete would
    # leave a row behind, so check again and clean up.
    session.expire_all()
    if session.get(Project, project_id) is None:
        preferences.delete(session, project_id)
        session.commit()
        raise HTTPException(404, "project not found")
    return {"human_imitation": row.human_imitation}


# ---------- preview ----------


@router.get("/{project_id}/preview")
def preview_status(project_id: str):
    return preview_manager.get(project_id).to_dict()


@router.post("/{project_id}/preview/start")
async def preview_start(project_id: str, session: Session = Depends(get_session)):
    _get_project(session, project_id)
    srv = await preview_manager.start(project_id)
    return srv.to_dict()


@router.post("/{project_id}/preview/stop")
async def preview_stop(project_id: str):
    return (await preview_manager.stop(project_id)).to_dict()
