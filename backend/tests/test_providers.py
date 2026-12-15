"""Model construction per provider."""

import httpx
import pytest

from app.config import get_settings
from app.llm import providers


@pytest.fixture
def with_key(monkeypatch):
    settings = get_settings().model_copy(update={"anthropic_api_key": "sk-ant-test"})
    monkeypatch.setattr(providers, "get_settings", lambda: settings)


@pytest.mark.usefixtures("with_key")
def test_claude_models_that_fix_their_sampling_get_no_temperature():
    llm = providers.get_chat_model("anthropic:claude-sonnet-5-5", temperature=0)
    assert llm.temperature is None
    llm._assert_valid_model_configuration({})  # what raised before: temperature=0


@pytest.mark.usefixtures("with_key")
def test_other_claude_models_keep_the_agent_temperature():
    assert providers.get_chat_model("anthropic:claude-opus-5-5", temperature=0.4).temperature == 0.4
    assert providers.get_chat_model("anthropic:claude-haiku-5-5", temperature=0).temperature == 0


def test_a_model_spec_names_the_provider_and_the_model():
    spec = providers.parse_model_spec("ollama:qwen2.5-coder:14b")
    assert (spec.provider, spec.model, spec.is_local) == ("ollama", "qwen2.5-coder:14b", True)
    assert str(spec) == "ollama:qwen2.5-coder:14b"
    assert not providers.parse_model_spec("anthropic:claude-opus-5-5").is_local


@pytest.mark.parametrize("bad", ["qwen", "gemini:pro", "ollama:", ":model"])
def test_a_bad_model_spec_is_rejected(bad):
    with pytest.raises(ValueError, match="invalid model spec"):
        providers.parse_model_spec(bad)


def test_local_models_use_the_server_set_in_the_ui():
    runtime = {
        "ollama_base_url": "http://gpu-box:11434",
        "openai_compatible_base_url": "http://gpu-box:1234/v1",
    }
    ollama = providers.get_chat_model("ollama:qwen2.5-coder:7b", runtime, max_tokens=99)
    assert (ollama.base_url, ollama.num_predict) == ("http://gpu-box:11434", 99)
    lm_studio = providers.get_chat_model("openai_compatible:qwen", runtime)
    assert str(lm_studio.openai_api_base) == "http://gpu-box:1234/v1"


def test_claude_without_an_api_key_says_what_to_set():
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        providers.get_chat_model("anthropic:claude-opus-5-5")


def _model_servers(handler, monkeypatch):
    """Answer the model-list requests with `handler` instead of real servers."""
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        providers.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )


@pytest.mark.usefixtures("with_key")
async def test_models_are_listed_per_provider(monkeypatch):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen:7b"}, {"name": "llama:3b"}]})
        return httpx.Response(200, json={"data": [{"id": "local-model"}]})

    _model_servers(handler, monkeypatch)
    out = await providers.list_available_models({})
    assert out["ollama"] == ["llama:3b", "qwen:7b"]
    assert out["openai_compatible"] == ["local-model"]
    assert out["anthropic"] == providers.CLAUDE_MODELS
    assert out["errors"] == {}


async def test_servers_that_are_down_are_reported_not_raised(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("refused")

    _model_servers(handler, monkeypatch)
    out = await providers.list_available_models({})
    assert out["ollama"] == [] and "Ollama not reachable" in out["errors"]["ollama"]
    assert "not reachable" in out["errors"]["openai_compatible"]
    assert out["errors"]["anthropic"] == "ANTHROPIC_API_KEY not set"


async def test_servers_that_answer_nonsense_are_reported_not_raised(monkeypatch):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, text="<html>not json</html>")
        return httpx.Response(200, json=["a list, not an object"])

    _model_servers(handler, monkeypatch)
    out = await providers.list_available_models({})
    assert "Ollama not reachable" in out["errors"]["ollama"]
    assert "not reachable" in out["errors"]["openai_compatible"]


async def test_a_mistyped_server_url_is_reported_not_raised():
    out = await providers.list_available_models(
        {"ollama_base_url": "http://[::1", "openai_compatible_base_url": "http://localhost:99999"}
    )
    assert "Ollama not reachable" in out["errors"]["ollama"]
    assert "not reachable" in out["errors"]["openai_compatible"]
