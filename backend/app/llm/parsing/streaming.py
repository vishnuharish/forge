"""The block a model is writing right now, while its output streams in (for live typing)."""

import re

from .cleanup import clean_path, strip_thinking

_ANY_OPEN_RE = re.compile(r"""<(file|edit)\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)


def current_block(text: str) -> tuple[str, str, str] | None:
    """The block being streamed right now: (kind 'file'|'edit', path, body so far)."""
    text = strip_thinking(text)
    opens = list(_ANY_OPEN_RE.finditer(text))
    if not opens:
        return None
    m = opens[-1]
    body = text[m.end() :]
    body = re.split(r"</(?:file|edit)\s*>", body, maxsplit=1, flags=re.IGNORECASE)[0]
    return m.group(1).lower(), clean_path(m.group(2)), body


def partial_file_body(body: str) -> str:
    """Clean a streaming <file> body: drop an opening ``` fence line and a trailing fence."""
    body = body.lstrip("\n")
    body = re.sub(r"^\s*```[\w+\-]*[ \t]*\n", "", body)
    body = re.sub(r"\n\s*`{1,3}\s*$", "\n", body)
    return body
