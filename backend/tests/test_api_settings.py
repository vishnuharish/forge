"""The model settings API: per-agent models and local server addresses, editable in the UI."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import settings as settings_api
from app.config import AGENTS, get_settings
from app.db import init_db


@pytest.fixture
def client():
    init_db()
    app = FastAPI()
    app.include_router(settings_api.router)
    return TestClient(app)


def test_defaults_come_from_the_environment(client):
    r = client.get("/api/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["agents"] == list(AGENTS)
    assert body["values"]["model.coder"] == get_settings().agent_default("coder")
    assert body["values"]["ollama_base_url"] == get_settings().ollama_base_url


def test_a_saved_model_is_used_from_then_on(client):
    r = client.put("/api/settings", json={"values": {"model.fixer": "anthropic:claude-opus-5-5"}})
    assert r.status_code == 200
    assert r.json()["values"]["model.fixer"] == "anthropic:claude-opus-5-5"
    assert (
        client.get("/api/settings").json()["values"]["model.fixer"] == "anthropic:claude-opus-5-5"
    )


def test_a_bad_model_spec_is_rejected_and_nothing_is_saved(client):
    r = client.put(
        "/api/settings",
        json={"values": {"model.coder": "ollama:qwen:7b", "model.fixer": "gpt4"}},
    )
    assert r.status_code == 400
    assert "invalid model spec" in r.json()["detail"]
    saved = client.get("/api/settings").json()["values"]
    assert saved["model.coder"] == get_settings().agent_default("coder")


def test_unknown_keys_are_ignored(client):
    r = client.put("/api/settings", json={"values": {"admin": "yes"}})
    assert r.status_code == 200
    assert "admin" not in r.json()["values"]


def test_the_model_list_comes_from_the_providers(client, monkeypatch):
    async def models(runtime):
        return {"ollama": ["qwen:7b"], "errors": {}}

    monkeypatch.setattr(settings_api, "list_available_models", models)
    assert client.get("/api/models").json() == {"ollama": ["qwen:7b"], "errors": {}}


def test_testing_a_model_reports_its_reply(client, monkeypatch):
    async def ok(spec, runtime):
        return "OK"

    monkeypatch.setattr(settings_api, "test_model", ok)
    r = client.post("/api/models/test", json={"model": "ollama:qwen:7b"})
    assert r.json() == {"ok": True, "reply": "OK"}


def test_a_model_that_fails_is_reported_not_raised(client, monkeypatch):
    async def down(spec, runtime):
        raise ConnectionError("Ollama is not running")

    monkeypatch.setattr(settings_api, "test_model", down)
    r = client.post("/api/models/test", json={"model": "ollama:qwen:7b"})
    assert r.status_code == 200
    assert r.json() == {"ok": False, "error": "ConnectionError: Ollama is not running"}
