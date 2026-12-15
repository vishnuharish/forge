import pytest

from app import db
from app.config import get_settings


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Each test gets its own workspace folder and database, and no Claude API key."""
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    db._engine = None  # the engine is cached; without this every test shares the first database
    yield
    if db._engine is not None:
        db._engine.dispose()
    db._engine = None
    get_settings.cache_clear()
