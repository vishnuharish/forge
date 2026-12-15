"""LLM provider layer: local (Ollama / OpenAI-compatible) and Anthropic Claude."""

from dataclasses import dataclass

import httpx
from langchain_core.language_models import BaseChatModel

from ..config import get_settings

PROVIDERS = ("ollama", "openai_compatible", "anthropic")
CLAUDE_MODELS = ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]
# These Claude models choose their own sampling (and think adaptively): the API rejects a
# temperature other than the default, so none is sent. Same list langchain-anthropic checks.
FIXED_SAMPLING_MODELS = ("claude-sonnet-5-5", "claude-fable-5", "claude-mythos-5-2")


@dataclass(frozen=True)
class ModelSpec:
    provider: str
    model: str

    @property
    def is_local(self) -> bool:
        return self.provider != "anthropic"

    def __str__(self) -> str:
        return f"{self.provider}:{self.model}"


def parse_model_spec(spec: str) -> ModelSpec:
    """'ollama:qwen2.5-coder:14b' -> ModelSpec('ollama', 'qwen2.5-coder:14b')."""
    provider, sep, model = spec.partition(":")
    if not sep or provider not in PROVIDERS or not model:
        raise ValueError(
            f"invalid model spec {spec!r}; expected 'provider:model' with provider in {PROVIDERS}"
        )
    return ModelSpec(provider, model)


def get_chat_model(
    spec: ModelSpec | str,
    runtime: dict[str, str] | None = None,
    *,
    temperature: float = 0.2,
    max_tokens: int = 8192,
) -> BaseChatModel:
    if isinstance(spec, str):
        spec = parse_model_spec(spec)
    s = get_settings()
    runtime = runtime or {}

    if spec.provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=spec.model,
            base_url=runtime.get("ollama_base_url") or s.ollama_base_url,
            temperature=temperature,
            num_predict=max_tokens,
            num_ctx=s.ollama_num_ctx,
        )
    if spec.provider == "openai_compatible":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=spec.model,
            base_url=runtime.get("openai_compatible_base_url") or s.openai_compatible_base_url,
            api_key="local",
            temperature=temperature,
            max_tokens=max_tokens,
        )
    if spec.provider == "anthropic":
        if not s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set in backend/.env")
        from langchain_anthropic import ChatAnthropic

        sampling = (
            {} if spec.model.startswith(FIXED_SAMPLING_MODELS) else {"temperature": temperature}
        )
        return ChatAnthropic(
            model=spec.model,
            api_key=s.anthropic_api_key,
            max_tokens=max_tokens,
            **sampling,
        )
    raise ValueError(f"unknown provider {spec.provider}")


async def list_available_models(runtime: dict[str, str]) -> dict[str, list[str] | str]:
    """Models per provider; local servers that are down yield an 'error' entry instead."""
    s = get_settings()
    out: dict = {"ollama": [], "openai_compatible": [], "anthropic": [], "errors": {}}
    # Each lookup catches everything: a server that is down, a mistyped URL in Settings (httpx
    # raises InvalidURL or an ExceptionGroup for those) or a reply of an unexpected shape must
    # become an error entry for that provider, never a failed list for all of them.
    async with httpx.AsyncClient(timeout=3) as client:
        try:
            r = await client.get(f"{runtime.get('ollama_base_url') or s.ollama_base_url}/api/tags")
            r.raise_for_status()
            out["ollama"] = sorted(m["name"] for m in r.json().get("models", []))
        except Exception as e:  # noqa: BLE001
            out["errors"]["ollama"] = f"Ollama not reachable: {e.__class__.__name__}"
        try:
            base = runtime.get("openai_compatible_base_url") or s.openai_compatible_base_url
            r = await client.get(f"{base.rstrip('/')}/models")
            r.raise_for_status()
            out["openai_compatible"] = sorted(m["id"] for m in r.json().get("data", []))
        except Exception as e:  # noqa: BLE001
            out["errors"]["openai_compatible"] = f"Server not reachable: {e.__class__.__name__}"
    if s.anthropic_api_key:
        out["anthropic"] = CLAUDE_MODELS
    else:
        out["errors"]["anthropic"] = "ANTHROPIC_API_KEY not set"
    return out


async def test_model(spec: str, runtime: dict[str, str]) -> str:
    llm = get_chat_model(spec, runtime, max_tokens=20)
    resp = await llm.ainvoke("Reply with exactly: OK")
    return str(resp.content)[:100]
