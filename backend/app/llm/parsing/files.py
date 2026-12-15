"""<file>, <dependency> and <delete> blocks: whole files and the changes around them."""

import re
from dataclasses import dataclass

from .cleanup import strip_fence, strip_thinking

_FILE_OPEN_RE = re.compile(r"""<file\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)
_FILE_CLOSE_RE = re.compile(r"</file\s*>", re.IGNORECASE)
_DEP_RE = re.compile(r"""<dependency\s+name\s*=\s*["']([^"']+)["']\s*/?>""", re.IGNORECASE)
_DELETE_RE = re.compile(r"""<delete\s+path\s*=\s*["']([^"']+)["']\s*/?>""", re.IGNORECASE)


@dataclass
class ParsedFile:
    path: str
    content: str
    complete: bool = True  # False when the closing tag was missing (likely truncated)


def parse_files(text: str) -> list[ParsedFile]:
    """Extract <file path="...">...</file> blocks.

    Handles: code fences inside or around blocks, missing closing tags (block ends at the
    next <file> or end of text), and duplicate paths (last one wins).
    """
    text = strip_thinking(text)
    opens = list(_FILE_OPEN_RE.finditer(text))
    result: dict[str, ParsedFile] = {}
    for i, m in enumerate(opens):
        start = m.end()
        limit = opens[i + 1].start() if i + 1 < len(opens) else len(text)
        close = _FILE_CLOSE_RE.search(text, start, limit)
        body = text[start : close.start() if close else limit]
        # A stray fence that wraps the *whole* response can leave a trailing ``` here.
        if not close:
            body = re.sub(r"\n\s*```\s*$", "", body.rstrip())
        content = strip_fence(body.strip("\n")).strip("\n") + "\n"
        path = m.group(1).strip().lstrip("./")
        if path.startswith("/"):
            path = path.lstrip("/")
        result[path] = ParsedFile(path, content, complete=close is not None)
    return list(result.values())


def parse_dependencies(text: str) -> list[str]:
    return sorted(set(_DEP_RE.findall(text)))


def parse_deletes(text: str) -> list[str]:
    return sorted(set(_DELETE_RE.findall(text)))
