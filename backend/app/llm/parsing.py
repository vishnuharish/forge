"""Lenient parsing of LLM output. Built for small local models that drift from the format."""

import json
import re
from dataclasses import dataclass

_FILE_OPEN_RE = re.compile(r"""<file\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)
_FILE_CLOSE_RE = re.compile(r"</file\s*>", re.IGNORECASE)
_DEP_RE = re.compile(r"""<dependency\s+name\s*=\s*["']([^"']+)["']\s*/?>""", re.IGNORECASE)
_DELETE_RE = re.compile(r"""<delete\s+path\s*=\s*["']([^"']+)["']\s*/?>""", re.IGNORECASE)
_FENCE_RE = re.compile(r"^\s*```[\w+\-]*\s*\n(.*?)\n?\s*```\s*$", re.DOTALL)
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@dataclass
class ParsedFile:
    path: str
    content: str
    complete: bool = True  # False when the closing tag was missing (likely truncated)


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks emitted by reasoning models (qwen3, deepseek-r1)."""
    return _THINK_RE.sub("", text)


def strip_fence(content: str) -> str:
    m = _FENCE_RE.match(content)
    return m.group(1) if m else content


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


# ---------------------------------------------------------------- incremental edits
#
# <edit path="src/App.tsx">
# <<<<<<< SEARCH
# old lines
# =======
# new lines
# >>>>>>> REPLACE
# </edit>

_EDIT_OPEN_RE = re.compile(r"""<edit\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)
_SEARCH_RE = re.compile(r"^<{5,}\s*SEARCH\s*$", re.MULTILINE)
_DIVIDER_RE = re.compile(r"^={5,}\s*$", re.MULTILINE)
_REPLACE_RE = re.compile(r"^>{5,}\s*REPLACE\s*$", re.MULTILINE)
_ANY_OPEN_RE = re.compile(r"""<(file|edit)\s+path\s*=\s*["']([^"']+)["']\s*>""", re.IGNORECASE)


class EditError(ValueError):
    pass


@dataclass
class EditBlock:
    search: str
    replace: str
    complete: bool = True  # False while the REPLACE part is still streaming


def _clean_path(p: str) -> str:
    return p.strip().lstrip("./").lstrip("/")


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
        result.setdefault(_clean_path(m.group(1)), []).extend(_blocks(body))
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


_add_imports = add_imports  # old private name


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


def current_block(text: str) -> tuple[str, str, str] | None:
    """The block being streamed right now: (kind 'file'|'edit', path, body so far)."""
    text = strip_thinking(text)
    opens = list(_ANY_OPEN_RE.finditer(text))
    if not opens:
        return None
    m = opens[-1]
    body = text[m.end() :]
    body = re.split(r"</(?:file|edit)\s*>", body, maxsplit=1, flags=re.IGNORECASE)[0]
    return m.group(1).lower(), _clean_path(m.group(2)), body


def partial_file_body(body: str) -> str:
    """Clean a streaming <file> body: drop an opening ``` fence line and a trailing fence."""
    body = body.lstrip("\n")
    body = re.sub(r"^\s*```[\w+\-]*[ \t]*\n", "", body)
    body = re.sub(r"\n\s*`{1,3}\s*$", "\n", body)
    return body


def parse_dependencies(text: str) -> list[str]:
    return sorted(set(_DEP_RE.findall(text)))


def parse_deletes(text: str) -> list[str]:
    return sorted(set(_DELETE_RE.findall(text)))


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
        # Scan for the outermost balanced {...} or [...]
        for opener, closer in (("{", "}"), ("[", "]")):
            start = cand.find(opener)
            if start == -1:
                continue
            depth, in_str, esc = 0, False, False
            for idx in range(start, len(cand)):
                ch = cand[idx]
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
                        snippet = cand[start : idx + 1]
                        # Trailing commas are a common local-model mistake.
                        snippet = re.sub(r",\s*([}\]])", r"\1", snippet)
                        try:
                            return json.loads(snippet)
                        except json.JSONDecodeError:
                            break
    raise ValueError("no valid JSON found in model output")
