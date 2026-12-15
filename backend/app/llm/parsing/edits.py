"""<edit> blocks with SEARCH/REPLACE hunks, and applying them to a file.

<edit path="src/App.tsx">
<<<<<<< SEARCH
old lines
=======
new lines
>>>>>>> REPLACE
</edit>
"""

import re
from dataclasses import dataclass

from .cleanup import clean_path, strip_thinking

_EDIT_OPEN_RE = re.compile(r"""<edit\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)
_SEARCH_RE = re.compile(r"^<{5,}\s*SEARCH\s*$", re.MULTILINE)
_DIVIDER_RE = re.compile(r"^={5,}\s*$", re.MULTILINE)
_REPLACE_RE = re.compile(r"^>{5,}\s*REPLACE\s*$", re.MULTILINE)


class EditError(ValueError):
    pass


@dataclass
class EditBlock:
    search: str
    replace: str
    complete: bool = True  # False while the REPLACE part is still streaming


def _blocks(body: str) -> list[EditBlock]:
    blocks, pos = [], 0
    while True:
        s = _SEARCH_RE.search(body, pos)
        if not s:
            break
        d = _DIVIDER_RE.search(body, s.end())
        if not d:
            break  # SEARCH part still streaming: nothing to apply yet
        r = _REPLACE_RE.search(body, d.end())
        search = body[s.end() + 1 : d.start()]
        replace = body[d.end() + 1 : r.start() if r else len(body)]
        blocks.append(EditBlock(search.rstrip("\n"), replace.rstrip("\n"), complete=r is not None))
        if not r:
            break
        pos = r.end()
    return blocks


def parse_edits(text: str) -> dict[str, list[EditBlock]]:
    """All <edit> blocks grouped by path, in order. Tolerates a missing </edit>."""
    text = strip_thinking(text)
    result: dict[str, list[EditBlock]] = {}
    opens = list(_EDIT_OPEN_RE.finditer(text))
    for i, m in enumerate(opens):
        end = opens[i + 1].start() if i + 1 < len(opens) else len(text)
        close = re.search(r"</edit\s*>", text[m.end() : end], re.IGNORECASE)
        body = text[m.end() : m.end() + close.start()] if close else text[m.end() : end]
        result.setdefault(clean_path(m.group(1)), []).extend(_blocks(body))
    return result


def _find_lines(content: str, search: str) -> list[tuple[int, int]]:
    """Every place `search` matches whole lines, ignoring indentation and trailing
    whitespace. Returns char spans."""
    c_lines = content.split("\n")
    s_lines = [line.strip() for line in search.split("\n")]
    while s_lines and not s_lines[0]:
        s_lines.pop(0)
    while s_lines and not s_lines[-1]:
        s_lines.pop()
    if not s_lines:
        return []
    n = len(s_lines)
    offsets = [0]
    for line in c_lines:
        offsets.append(offsets[-1] + len(line) + 1)
    spans = []
    for i in range(len(c_lines) - n + 1):
        if all(c_lines[i + j].strip() == s_lines[j] for j in range(n)):
            spans.append((offsets[i], offsets[i + n] - 1))
    return spans


def _exact_spans(content: str, search: str) -> list[tuple[int, int]]:
    """Exact occurrences of `search` that cover whole lines: only whitespace may sit before it
    on its first line or after it on its last. A match inside a line (`<div>` in
    `<div>Balance</div>`) would cut the line in two and break the code."""
    spans, start = [], 0
    while (idx := content.find(search, start)) != -1:
        end = idx + len(search)
        line_start = content.rfind("\n", 0, idx) + 1
        line_end = content.find("\n", end)
        line_end = len(content) if line_end == -1 else line_end
        if not content[line_start:idx].strip() and not content[end:line_end].strip():
            spans.append((idx, end))
        start = idx + 1
    return spans


_IMPORTS_ONLY_RE = re.compile(r"""(?:\s*import\b[^;'"]*["'][^"']+["']\s*;?)+\s*""")
_IMPORT_END_RE = re.compile(r"""(?:\bfrom\s*|^\s*import\s*)["'][^"']+["']\s*;?\s*$""")


def _imports_end(lines: list[str]) -> int:
    """Index of the line after the last import at the top of a file."""
    end, i = 0, 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s.startswith(("//", "/*", "*")):
            i += 1
            continue
        if not s.startswith("import"):
            break
        j = i  # an import can span lines: `import {\n  a,\n} from "x";`
        while j < len(lines) and not _IMPORT_END_RE.search(lines[j]):
            j += 1
        if j == len(lines):
            break
        end = i = j + 1
    return end


def add_imports(content: str, imports: str) -> str:
    """Insert import lines after the file's existing imports, skipping exact duplicates."""
    lines = content.split("\n")
    present = {line.strip() for line in lines}
    new = [
        line
        for line in imports.strip("\n").split("\n")
        if line.strip() not in present or not line.strip()
    ]
    if not any(line.strip() for line in new):
        return content
    at = _imports_end(lines)
    return "\n".join(lines[:at] + new + lines[at:])


def apply_edit(content: str, block: EditBlock) -> str:
    if not block.search.strip():
        # Models use an empty SEARCH to add an import; anything else has no clear place to go.
        if _IMPORTS_ONLY_RE.fullmatch(block.replace):
            return add_imports(content, block.replace)
        raise EditError("SEARCH is empty: copy the exact lines to replace into SEARCH")
    spans = _exact_spans(content, block.search) or _find_lines(content, block.search)
    first = block.search.strip().split("\n")[0][:80]
    if not spans:
        raise EditError(f"SEARCH text not found as whole lines: {first!r}")
    if len(spans) > 1:
        raise EditError(
            f"SEARCH text matches {len(spans)} places: {first!r}; "
            "include more lines so it is unique"
        )
    start, end = spans[0]
    return content[:start] + block.replace + content[end:]


def apply_edits(content: str, blocks: list[EditBlock], *, lenient: bool = False) -> str:
    """Apply blocks in order. With lenient=True (live preview) failures are skipped."""
    for b in blocks:
        try:
            content = apply_edit(content, b)
        except EditError:
            if not lenient:
                raise
    return content
