"""The database engine and the runtime settings stored in it."""

from collections.abc import Iterator

from sqlmodel import Session, SQLModel, create_engine, select

from .config import AGENTS, get_settings
from .models import SettingKV

_engine = None


def engine():
    """SQLite (default) or Postgres, chosen by DATABASE_URL, e.g.
    postgresql+psycopg://forge:secret@localhost:5432/forge"""
    global _engine
    if _engine is None:
        url = get_settings().database_url
        if url.startswith("sqlite"):
            # FastAPI runs sync endpoints in a thread pool; SQLite must allow that.
            _engine = create_engine(url, connect_args={"check_same_thread": False})
        else:
            # pre_ping drops connections the server closed (e.g. after a Postgres restart).
            _engine = create_engine(url, pool_pre_ping=True)
    return _engine


def init_db() -> None:
    """Create missing tables at startup (new tables need no migration)."""
    SQLModel.metadata.create_all(engine())


def get_session() -> Iterator[Session]:
    """A session per request (FastAPI dependency)."""
    with Session(engine()) as session:
        yield session


def _defaults() -> dict[str, str]:
    """The settings the Settings page can change, with their values from backend/.env."""
    settings = get_settings()
    defaults = {f"model.{agent}": settings.agent_default(agent) for agent in AGENTS}
    defaults["ollama_base_url"] = settings.ollama_base_url
    defaults["openai_compatible_base_url"] = settings.openai_compatible_base_url
    return defaults


def load_runtime_settings() -> dict[str, str]:
    """The defaults, overridden by what was saved from the Settings page."""
    values = _defaults()
    with Session(engine()) as session:
        for row in session.exec(select(SettingKV)).all():
            if row.key in values:
                values[row.key] = row.value
    return values


def save_runtime_settings(updates: dict[str, str]) -> dict[str, str]:
    """Save the known keys (others are ignored) and return all settings as they now are."""
    allowed = _defaults().keys()
    with Session(engine()) as session:
        for key, value in updates.items():
            if key not in allowed:
                continue
            row = session.get(SettingKV, key)
            if row:
                row.value = value
            else:
                session.add(SettingKV(key=key, value=value))
        session.commit()
    return load_runtime_settings()
