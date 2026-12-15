"""Fixtures for the pipeline tests: a project from the template, and no npm."""

import pytest

from app.agents import reviewer as reviewer_mod
from app.runtime.builder import BuildError
from app.runtime.workspace import Workspace


@pytest.fixture
def ws():
    w = Workspace("p1")
    w.create_from_template()
    return w


@pytest.fixture
def fake_runtime(monkeypatch):
    """No npm: installs are no-ops and the build result is scripted per test."""
    results: list[list[BuildError]] = []

    async def fake_check(_ws):
        return results.pop(0) if results else []

    async def noop(*_a, **_kw):
        return ""

    monkeypatch.setattr(reviewer_mod, "check_project", fake_check)
    monkeypatch.setattr(reviewer_mod.preview_manager, "ensure_installed", noop)
    monkeypatch.setattr(reviewer_mod.preview_manager, "add_dependencies", noop)
    return results
