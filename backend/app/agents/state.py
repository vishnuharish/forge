"""The state the agents pass along the graph: each node returns the keys it changes."""

from typing import Literal, TypedDict

Intent = Literal["new_app", "edit", "question"]


class PlannedFile(TypedDict):
    """One file of the Architect's plan."""

    path: str
    purpose: str
    depends_on: list[str]


class BuildState(TypedDict, total=False):
    project_id: str
    user_message: str
    history: list[dict]  # previous chat turns: {"role", "content"}
    project_context: str  # stored spec + earlier change requests (project_context.py)
    intent: Intent
    spec: str  # planner output (markdown)
    file_plan: list[PlannedFile]  # architect output
    deletes: list[str]
    dependencies: list[str]  # npm packages requested by agents
    written_files: list[str]
    build_errors: list[dict]  # [{"file", "line", "column", "message"}]
    fix_round: int
    fix_attempts: list[dict]  # one per fix round: files, change, outcome (fixer.py, reviewer.py)
    fix_backup: dict[str, str | None]  # file contents before the last fix round; None = new file
    reply: str
