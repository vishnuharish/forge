"""Names vulture reports as unused that are used where it cannot see: by string key, by the
database or the API, or by pydantic. Every entry says where it is used.

Run `uv run vulture` (configured in pyproject.toml); add a name here only after checking it.
"""

from app.agents.state import BuildState
from app.config import Settings
from app.models import Message, Project

# Graph state keys, read and written as state["..."] by the agents.
BuildState.deletes
BuildState.written_files
BuildState.build_errors
BuildState.fix_round
BuildState.fix_attempts
BuildState.fix_backup

# pydantic-settings reads model_config; the per-agent models are read with
# getattr(self, f"{agent}_model") in Settings.agent_default.
Settings.model_config
Settings.router_model
Settings.planner_model
Settings.architect_model
Settings.coder_model
Settings.fixer_model
Settings.responder_model

# Database columns, sent to the frontend by the project and chat APIs.
Project.description
Project.created_at
Message.created_at
