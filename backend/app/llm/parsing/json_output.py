"""JSON in a model's reply: fenced, bare, or with the trailing commas small models leave."""

import json
import re

from .cleanup import strip_thinking


def extract_json(text: str) -> dict | list:
    """Find and parse the first JSON object/array in text (fenced or bare)."""
    text = strip_thinking(text).strip()
    fenced = re.search(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.DOTALL)
    candidates = [fenced.group(1)] if fenced else []
    candidates.append(text)
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            pass
        for opener, closer in (("{", "}"), ("[", "]")):
            snippet = _first_balanced(cand, opener, closer)
            if snippet is None:
                continue
            # Trailing commas are a common local-model mistake.
            snippet = re.sub(r",\s*([}\]])", r"\1", snippet)
            try:
                return json.loads(snippet)
            except json.JSONDecodeError:
                continue
    raise ValueError("no valid JSON found in model output")


def _first_balanced(text: str, opener: str, closer: str) -> str | None:
    """The first balanced {...} or [...] in text; brackets inside strings don't count."""
    start = text.find(opener)
    if start == -1:
        return None
    depth, in_str, esc = 0, False, False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]
    return None
