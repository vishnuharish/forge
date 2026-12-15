"""What a project file exports, where an import points, and the exports list the agents get."""

import posixpath
import re
from dataclasses import dataclass, field

from ..workspace import Workspace

SOURCE_SUFFIXES = (".ts", ".tsx")
_RESOLVE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx")

_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT_RE = re.compile(r"^\s*//.*$", re.M)
_DEFAULT_DECL_RE = re.compile(
    r"^\s*export\s+default\s+(?:async\s+)?(?:function\s*\*?|class)\s*([A-Za-z_$][\w$]*)?", re.M
)
_DEFAULT_NAME_RE = re.compile(r"^\s*export\s+default\s+([A-Za-z_$][\w$]*)\s*;?\s*$", re.M)
_DEFAULT_ANY_RE = re.compile(r"^\s*export\s+default\b", re.M)
_VALUE_DECL_RE = re.compile(
    r"^\s*export\s+(?:declare\s+)?(?:async\s+)?"
    r"(?:function\s*\*?|const\s+enum|const|let|var|(?:abstract\s+)?class|enum)\s+([A-Za-z_$][\w$]*)",
    re.M,
)
_TYPE_DECL_RE = re.compile(
    r"^\s*export\s+(?:declare\s+)?(?:interface|type)\s+([A-Za-z_$][\w$]*)", re.M
)
_EXPORT_LIST_RE = re.compile(r"^\s*export\s+(type\s+)?\{([^}]*)\}", re.M)


@dataclass
class Exports:
    default: str | None = None  # name of the default export; "" if it is anonymous
    values: set[str] = field(default_factory=set)
    types: set[str] = field(default_factory=set)

    @property
    def has_default(self) -> bool:
        return self.default is not None

    def names(self) -> set[str]:
        return self.values | self.types


def _strip_comments(text: str) -> str:
    return _LINE_COMMENT_RE.sub("", _BLOCK_COMMENT_RE.sub("", text))


def module_exports(text: str) -> Exports:
    """The default, value and type exports of a TypeScript module."""
    text = _strip_comments(text)
    ex = Exports()
    ex.values.update(_VALUE_DECL_RE.findall(text))
    ex.types.update(_TYPE_DECL_RE.findall(text))
    for type_only, body in _EXPORT_LIST_RE.findall(text):
        for item in body.split(","):
            item = item.strip()
            if not item:
                continue
            is_type = bool(type_only)
            if item.startswith("type "):
                is_type, item = True, item[5:].strip()
            local, _, alias = item.partition(" as ")
            name = (alias or local).strip()
            if name == "default":
                ex.default = local.strip()
            elif name:
                (ex.types if is_type else ex.values).add(name)
    if m := _DEFAULT_DECL_RE.search(text):
        ex.default = m.group(1) or ""
    elif m := _DEFAULT_NAME_RE.search(text):
        ex.default = m.group(1)
    elif ex.default is None and _DEFAULT_ANY_RE.search(text):
        ex.default = ""  # e.g. `export default () => …` or `export default { … }`
    return ex


def resolve_module(ws: Workspace, from_file: str, spec: str) -> str | None:
    """The project file an import spec points to, or None for packages and missing files."""
    if spec.startswith("@/"):
        base = "src/" + spec[2:]
    elif spec.startswith(("./", "../")):
        base = posixpath.normpath(posixpath.join(posixpath.dirname(from_file), spec))
    else:
        return None  # an npm package
    if base.startswith("../") or base == "..":
        return None
    candidates = [base] if posixpath.splitext(base)[1] else []
    candidates += [base + s for s in _RESOLVE_SUFFIXES]
    candidates += [f"{base}/index{s}" for s in _RESOLVE_SUFFIXES]
    return next((c for c in candidates if ws.exists_file(c)), None)


def _manifest_line(path: str, ex: Exports) -> str | None:
    parts: list[str] = []
    if ex.has_default:
        parts.append(f"default {ex.default}" if ex.default else "default (anonymous)")
    parts += sorted(ex.values)
    parts += [f"type {t}" for t in sorted(ex.types)]
    return f"{path}: {', '.join(parts)}" if parts else None


def exports_manifest(ws: Workspace, paths: list[str], max_chars: int = 1500) -> str:
    """One line per file with its exports, e.g. `src/types.ts: type Account, type Loan`.

    Kept short (max_chars) because on CPU every prompt token costs time.
    """
    sources = [p for p in paths if p.endswith(SOURCE_SUFFIXES)]
    lines: list[str] = []
    total = 0
    for i, path in enumerate(sources):
        try:
            line = _manifest_line(path, module_exports(ws.read(path)))
        except (OSError, ValueError):  # WorkspaceError is a ValueError
            continue
        if line is None:
            continue
        if total + len(line) > max_chars:
            lines.append(f"(+{len(sources) - i} more files not listed)")
            break
        lines.append(line)
        total += len(line) + 1
    return "\n".join(lines)
