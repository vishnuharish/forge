"""Model construction per provider."""

import pytest

from app.config import get_settings
from app.llm import providers


@pytest.fixture
def with_key(monkeypatch):
    settings = get_settings().model_copy(update={"anthropic_api_key": "sk-ant-test"})
    monkeypatch.setattr(providers, "get_settings", lambda: settings)


def test_claude_models_that_fix_their_sampling_get_no_temperature(with_key):
    llm = providers.get_chat_model("anthropic:claude-sonnet-5-5", temperature=0)
    assert llm.temperature is None
    llm._assert_valid_model_configuration({})  # what raised before: temperature=0


def test_other_claude_models_keep_the_agent_temperature(with_key):
    assert providers.get_chat_model("anthropic:claude-opus-5-5", temperature=0.4).temperature == 0.4
    assert providers.get_chat_model("anthropic:claude-haiku-5-5", temperature=0).temperature == 0
