"""Removing what models wrap around their output: thinking blocks, code fences, path noise."""

import re

_FENCE_RE = re.compile(r"^\s*```[\w+\-]*\s*\n(.*?)\n?\s*```\s*$", re.DOTALL)
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks emitted by reasoning models (qwen3, deepseek-r1)."""
    return _THINK_RE.sub("", text)


def strip_fence(content: str) -> str:
    m = _FENCE_RE.match(content)
    return m.group(1) if m else content


def clean_path(p: str) -> str:
    return p.strip().lstrip("./").lstrip("/")
