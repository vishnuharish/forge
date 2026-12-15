"""Database tables."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import DateTime
from sqlmodel import JSON, Column, Field, SQLModel


def _now() -> datetime:
    return datetime.now(UTC)


def _id() -> str:
    """A short project id; it is also the project's folder name."""
    return uuid4().hex[:12]


class Project(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    name: str
    description: str = ""
    created_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))


class Message(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    project_id: str = Field(index=True, foreign_key="project.id")
    role: str  # "user" | "assistant"
    content: str
    # Agent timeline events for assistant messages (agent steps, files written, errors).
    events: list = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))


class SettingKV(SQLModel, table=True):
    """A setting saved from the Settings page (db.load_runtime_settings)."""

    key: str = Field(primary_key=True)
    value: str


class ProjectSpec(SQLModel, table=True):
    """What a project is meant to be: the Planner's spec plus every change asked for since.

    Given to the agents on each edit so they stay true to the app's purpose. A table of its
    own (not columns on `project`) so existing databases get it from create_all, no migration.
    """

    project_id: str = Field(primary_key=True, foreign_key="project.id")
    spec: str = ""
    # [{"request": str, "files": [str], "at": iso time}], oldest first
    changes: list = Field(default_factory=list, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))


class ProjectPreferences(SQLModel, table=True):
    """How the user wants the agents to work on a project, set from the project page.

    A table of its own, like `ProjectSpec`, so existing databases get it from create_all.
    A project without a row uses the defaults below.
    """

    project_id: str = Field(primary_key=True, foreign_key="project.id")
    # On: code is typed live and committed file by file, like a person would.
    # Off: files appear when written, with one commit per build and per fix round.
    human_imitation: bool = True
    updated_at: datetime = Field(default_factory=_now, sa_type=DateTime(timezone=True))
