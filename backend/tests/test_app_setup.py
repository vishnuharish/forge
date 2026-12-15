"""App startup and logging: log files, the project id on each line, the LLM I/O log."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.logging_setup import current_project, current_run, llm_io_log, setup_logging


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    """Log into a temporary folder, and put the global logging setup back afterwards."""
    root, access = logging.getLogger(), logging.getLogger("uvicorn.access")
    saved = (
        root.handlers[:],
        root.level,
        llm_io_log.handlers[:],
        llm_io_log.level,
        llm_io_log.propagate,
    )
    saved_filters = access.filters[:]
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    get_settings.cache_clear()
    yield tmp_path / "logs"
    for handler in root.handlers + llm_io_log.handlers:
        handler.close()
    root.handlers, root.level = saved[0], saved[1]
    llm_io_log.handlers, llm_io_log.level, llm_io_log.propagate = saved[2], saved[3], saved[4]
    access.filters = saved_filters


def test_every_line_names_the_project_and_the_run(log_dir):
    setup_logging(get_settings())
    project, run = current_project.set("bank123"), current_run.set("9f3a01c2")
    try:
        logging.getLogger("forge.test").warning("build: 2 error(s)")
    finally:
        current_project.reset(project)
        current_run.reset(run)
    logging.getLogger("forge.test").warning("outside a run")
    lines = (log_dir / "forge.log").read_text().splitlines()
    assert "[bank123 9f3a01c2] forge.test: build: 2 error(s)" in lines[0]
    assert "[- -] forge.test: outside a run" in lines[1]


def test_prompts_and_replies_are_logged_only_when_asked(log_dir, monkeypatch):
    monkeypatch.setenv("LOG_LLM_IO", "false")  # whatever backend/.env says
    get_settings.cache_clear()
    setup_logging(get_settings())
    llm_io_log.debug("PROMPT secret")
    assert not (log_dir / "llm_io.log").exists()

    monkeypatch.setenv("LOG_LLM_IO", "true")
    get_settings.cache_clear()
    setup_logging(get_settings())
    llm_io_log.debug("PROMPT write App.tsx")
    assert "PROMPT write App.tsx" in (log_dir / "llm_io.log").read_text()
    assert "PROMPT" not in (log_dir / "forge.log").read_text()  # kept out of the main log


def test_the_uis_polling_requests_are_not_logged(log_dir):
    setup_logging(get_settings())
    access = logging.getLogger("uvicorn.access")
    access.info('127.0.0.1 - "GET /api/projects/abc/preview HTTP/1.1" 200')
    access.info('127.0.0.1 - "PUT /api/projects/abc/file HTTP/1.1" 200')
    log = (log_dir / "forge.log").read_text()
    assert "PUT /api/projects/abc/file" in log
    assert "/preview" not in log


def test_the_app_starts_creates_its_tables_and_answers(log_dir):
    from app.main import app  # here, not at the top: importing it sets up logging

    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"ok": True}
        assert client.get("/api/projects").json() == []
