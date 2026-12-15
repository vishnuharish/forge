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
    SQLModel.metadata.create_all(engine())


def get_session() -> Iterator[Session]:
    with Session(engine()) as session:
        yield session


# ---- runtime settings (editable from the UI, defaults from .env) ----


def _defaults() -> dict[str, str]:
    s = get_settings()
    d = {f"model.{a}": s.agent_default(a) for a in AGENTS}
    d["ollama_base_url"] = s.ollama_base_url
    d["openai_compatible_base_url"] = s.openai_compatible_base_url
    return d


def load_runtime_settings() -> dict[str, str]:
    values = _defaults()
    with Session(engine()) as session:
        for row in session.exec(select(SettingKV)).all():
            if row.key in values:
                values[row.key] = row.value
    return values


def save_runtime_settings(updates: dict[str, str]) -> dict[str, str]:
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
