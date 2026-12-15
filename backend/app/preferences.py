"""Per-project preferences (today: the human imitation toggle).

A run reads them once, when it starts, so changing a preference mid-build affects the next run.
"""

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from .db import engine
from .models import ProjectPreferences


def load(project_id: str) -> ProjectPreferences:
    """The project's preferences; the defaults when none were saved."""
    with Session(engine()) as session:
        row = session.get(ProjectPreferences, project_id)
        if row is None:
            return ProjectPreferences(project_id=project_id)
        session.expunge(row)
        return row


def save(session: Session, project_id: str, *, human_imitation: bool) -> ProjectPreferences:
    """Save in the caller's session, the one that checked the project exists.

    Two quick saves on a project with no row can both try to insert it: the loser hits the
    primary key, rolls back and updates the row the winner made.
    """
    for attempt in range(2):
        row = session.get(ProjectPreferences, project_id)
        if row is None:
            row = ProjectPreferences(project_id=project_id)
        row.human_imitation = human_imitation
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if attempt:
                raise
            continue
        session.refresh(row)
        return row
    raise AssertionError("unreachable")


def delete(session: Session, project_id: str) -> None:
    """Remove the project's preferences as part of deleting the project (caller commits)."""
    row = session.get(ProjectPreferences, project_id)
    if row:
        session.delete(row)
