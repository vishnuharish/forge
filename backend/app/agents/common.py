"""Shared helpers for agent nodes: model lookup, event emission, streaming."""

import logging
import time
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from ..llm.parsing import strip_thinking
from ..llm.providers import ModelSpec, get_chat_model, parse_model_spec
from ..logging_setup import llm_io_log

PROMPTS_DIR = Path(__file__).parent / "prompts"

Emit = Callable[[dict], Awaitable[None]]

log = logging.getLogger("forge.llm")


async def _noop(_: dict) -> None:
    return None


@lru_cache
def load_prompt(name: str) -> str:
    """An agent's system prompt from prompts/<name>.md (read once)."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def _configurable(config: RunnableConfig) -> dict:
    """What run_build put in the run's config: emit, runtime settings, fakes, the run's mode."""
    return (config or {}).get("configurable", {})


def get_emit(config: RunnableConfig) -> Emit:
    return _configurable(config).get("emit") or _noop


def get_runtime(config: RunnableConfig) -> dict[str, str]:
    return _configurable(config).get("runtime") or {}


def human_imitation(config: RunnableConfig) -> bool:
    """On (the default): the Coder and Fixer type code live and commit file by file.
    Off: files appear when written, with one commit per build and per fix round."""
    return bool(_configurable(config).get("human_imitation", True))


def agent_spec(config: RunnableConfig, agent: str) -> ModelSpec:
    """The model chosen for `agent` in Settings; the Coder's when it has none of its own."""
    runtime = get_runtime(config)
    return parse_model_spec(runtime.get(f"model.{agent}") or runtime.get("model.coder", ""))


def agent_model(config: RunnableConfig, agent: str, **kw) -> BaseChatModel:
    """Model for an agent. Tests inject fakes via configurable['models'][agent]."""
    fakes = _configurable(config).get("models") or {}
    if agent in fakes:
        return fakes[agent]
    return get_chat_model(agent_spec(config, agent), get_runtime(config), **kw)


def agent_is_local(config: RunnableConfig, agent: str) -> bool:
    """True for a local model (and for test fakes): agents give those smaller prompts."""
    if agent in (_configurable(config).get("models") or {}):
        return True
    try:
        return agent_spec(config, agent).is_local
    except ValueError:
        return True


def history_messages(history: list[dict], limit: int = 6) -> list[BaseMessage]:
    """The last `limit` chat turns as messages, each cut to 2000 characters."""
    msgs: list[BaseMessage] = []
    for turn in history[-limit:]:
        content = turn["content"][:2000]
        msgs.append(HumanMessage(content) if turn["role"] == "user" else AIMessage(content))
    return msgs


async def run_llm(
    llm: BaseChatModel,
    messages: list[BaseMessage],
    emit: Emit,
    agent: str,
    *,
    stream_tokens: bool = False,
    meta: dict | None = None,
    on_text: Callable[[str], Awaitable[None]] | None = None,
) -> str:
    """Stream a completion, emitting progress (and optionally token) events. Returns full text.

    Token events carry only *visible* text: <think> sections from reasoning models are hidden.
    """
    parts: list[str] = []
    emitted = 0
    last_flush = time.monotonic()

    async def flush() -> None:
        nonlocal emitted
        full = "".join(parts)
        if stream_tokens:
            visible = _visible(full)
            if len(visible) > emitted:
                await emit({"type": "token", "agent": agent, "text": visible[emitted:]})
                emitted = len(visible)
        else:
            await emit({"type": "progress", "agent": agent, "chars": len(full), **(meta or {})})
        if on_text:
            await on_text(full)

    model = _model_name(llm)
    label = agent + (f" {meta['path']}" if meta and meta.get("path") else "")  # "coder src/App.tsx"
    prompt_chars = sum(len(str(m.content)) for m in messages)
    log.info(
        "%s -> %s: request (%d messages, %d prompt chars)",
        label,
        model,
        len(messages),
        prompt_chars,
    )
    _warn_if_prompt_too_long(llm, label, prompt_chars)
    start = time.monotonic()
    first_token: float | None = None
    tokens_in = tokens_out = 0

    try:
        async for chunk in llm.astream(messages):
            usage = getattr(chunk, "usage_metadata", None) or {}
            tokens_in += usage.get("input_tokens", 0) or 0
            tokens_out += usage.get("output_tokens", 0) or 0
            text = _chunk_text(chunk.content)
            if not text:
                continue
            if first_token is None:
                first_token = time.monotonic() - start
            parts.append(text)
            if time.monotonic() - last_flush > (0.12 if on_text else 0.25):
                await flush()
                last_flush = time.monotonic()
        await flush()
    # BaseException on purpose: a cancelled or failed call is logged with the partial output
    # it got so far, then re-raised unchanged.
    except BaseException as e:
        log.error(
            "%s -> %s: FAILED after %.1fs (%d chars received): %s: %s",
            label,
            model,
            time.monotonic() - start,
            len("".join(parts)),
            e.__class__.__name__,
            str(e)[:500],
        )
        _log_io(label, model, messages, "".join(parts) + f"\n\n[FAILED: {e!r}]")
        raise

    raw = "".join(parts)
    took = time.monotonic() - start
    gen_time = took - (first_token or 0)
    speed = f", {tokens_out / gen_time:.1f} tok/s" if tokens_out and gen_time > 0 else ""
    log.info(
        "%s -> %s: done in %.1fs (first token %.1fs, %d chars out, tokens in/out %s/%s%s)",
        label,
        model,
        took,
        first_token or 0,
        len(raw),
        tokens_in or "?",
        tokens_out or "?",
        speed,
    )
    if not raw.strip():
        log.warning("%s -> %s: model returned an EMPTY response", label, model)
    _log_io(label, model, messages, raw)
    return strip_thinking(raw).strip()


def _warn_if_prompt_too_long(llm: BaseChatModel, label: str, prompt_chars: int) -> None:
    """Ollama silently drops the start of a prompt that does not fit its context window."""
    num_ctx = getattr(llm, "num_ctx", None)
    if not isinstance(num_ctx, int) or num_ctx <= 0:
        return
    estimate = prompt_chars // 3  # rough: code averages ~3-4 chars per token
    if estimate > num_ctx * 0.75:
        log.warning(
            "%s: prompt is ~%d tokens, context window is %d: the model may lose "
            "the start of the prompt or have no room to reply. Raise OLLAMA_NUM_CTX "
            "if you have the memory.",
            label,
            estimate,
            num_ctx,
        )


def _chunk_text(content: str | list) -> str:
    """A streamed chunk's text; Anthropic sends a list of content blocks instead of a string."""
    if isinstance(content, str):
        return content
    return "".join(c.get("text", "") for c in content if isinstance(c, dict))


def _model_name(llm: BaseChatModel) -> str:
    """'ollama:qwen2.5-coder:7b', in the same form as the model setting, for the log."""
    name = getattr(llm, "model", None) or getattr(llm, "model_name", None)
    provider = {
        "ChatOllama": "ollama",
        "ChatOpenAI": "openai_compatible",
        "ChatAnthropic": "anthropic",
    }.get(type(llm).__name__, type(llm).__name__)
    return f"{provider}:{name}" if name else provider


def _log_io(who: str, model: str, messages: list[BaseMessage], response: str) -> None:
    """The full prompt and reply in llm_io.log, when LOG_LLM_IO is on."""
    if not llm_io_log.isEnabledFor(logging.DEBUG):
        return
    bar = "=" * 80
    prompt = "\n\n".join(f"--- {m.type.upper()} ---\n{m.content}" for m in messages)
    llm_io_log.debug(
        "%s\n%s -> %s\n%s\n%s\n--- RESPONSE ---\n%s\n", bar, who, model, bar, prompt, response
    )


def _visible(text: str) -> str:
    """The text the user may see so far: no thinking, not even an unfinished <think> block."""
    text = strip_thinking(text)
    open_idx = text.find("<think>")
    return (text[:open_idx] if open_idx != -1 else text).lstrip()


def system(text: str) -> SystemMessage:
    """A system message (shorthand for the agents' message lists)."""
    return SystemMessage(text)
