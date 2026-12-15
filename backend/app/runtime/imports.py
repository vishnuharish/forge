"""What each project file exports, and where an import points.

The Coder writes files one at a time, and small models often get the contract between them
wrong: a named import of a default export, a type used but never imported, a module that was
never written. These helpers read the real exports so the agents can be told them, and so
simple mismatches can be fixed without a model call.

Parsing is by regex, not a TypeScript parser: a construct it does not recognise only means a
name is missing from the list, never a wrong one.
"""

import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from ..llm.parsing import add_imports
from .builder import error_code
from .workspace import Workspace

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


# ------------------------------------------------------------------ import statements

_IMPORT_STMT_RE = re.compile(
    r"""^[ \t]*import\s+(?P<type>type\s+)?(?P<clause>[^;'"]*?)\s*from\s*(?P<q>["'])(?P<spec>[^"']+)(?P=q)[ \t]*;?""",
    re.M,
)


@dataclass
class ImportName:
    imported: str  # the name the module exports
    local: str  # the name used in this file
    is_type: bool = False  # `{ type X }`

    def render(self) -> str:
        alias = f" as {self.local}" if self.local != self.imported else ""
        return f"{'type ' if self.is_type else ''}{self.imported}{alias}"


@dataclass
class ImportStmt:
    start: int
    end: int
    spec: str
    quote: str
    type_only: bool = False  # `import type …`
    default: str | None = None
    namespace: str | None = None  # `* as X`
    names: list[ImportName] = field(default_factory=list)

    def render(self) -> str:
        """The statement as code, or "" when it no longer imports anything."""
        clause = [c for c in (self.default, self.namespace and f"* as {self.namespace}") if c]
        if self.names:
            clause.append("{ " + ", ".join(n.render() for n in self.names) + " }")
        if not clause:
            return ""
        kind = "import type" if self.type_only else "import"
        return f"{kind} {', '.join(clause)} from {self.quote}{self.spec}{self.quote};"


def parse_imports(text: str) -> list[ImportStmt]:
    """The `import … from "…"` statements of a file (side-effect imports are skipped)."""
    stmts: list[ImportStmt] = []
    for m in _IMPORT_STMT_RE.finditer(text):
        stmt = ImportStmt(m.start(), m.end(), m["spec"], m["q"], type_only=bool(m["type"]))
        clause = m["clause"].strip()
        braces = re.search(r"\{([^}]*)\}", clause)
        if braces:
            for item in braces[1].split(","):
                item = " ".join(item.split())
                if not item:
                    continue
                is_type = item.startswith("type ")
                imported, _, local = item.removeprefix("type ").partition(" as ")
                stmt.names.append(
                    ImportName(imported.strip(), (local or imported).strip(), is_type)
                )
            clause = (clause[: braces.start()] + clause[braces.end() :]).strip()
        for part in (p.strip() for p in clause.split(",")):
            if part.startswith("*"):
                stmt.namespace = part.split(" as ", 1)[-1].strip()
            elif part:
                stmt.default = part
        stmts.append(stmt)
    return stmts


def _replace_spans(text: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply (start, end, replacement) edits; an empty replacement also drops its newline."""
    for start, end, new in sorted(edits, reverse=True):
        if not new and text[end : end + 1] == "\n":
            end += 1
        text = text[:start] + new + text[end:]
    return text


# ------------------------------------------------------------------ automatic fixes


@dataclass
class AutofixResult:
    backup: dict[str, str] = field(default_factory=dict)  # path -> content before the fixes
    notes: list[str] = field(default_factory=list)  # one line per fix, for the timeline and logs


# A rule gets (workspace, path, file text, error) and returns (new text, note), or None when it
# has no single safe answer.
Rule = Callable[[Workspace, str, str, dict], "tuple[str, str] | None"]

_QUOTED_RE = re.compile(r"'([^']+)'")
_UNEDITABLE = {"src/main.tsx"}


def _first_quoted(error: dict) -> str | None:
    m = _QUOTED_RE.search(str(error.get("message", "")).split("\n")[0])
    return m.group(1) if m else None


def fix_type_only_value_import(_ws: Workspace, _path: str, text: str, error: dict):
    """TS1361: a value (hook, component, function) imported with `import type`."""
    name = _first_quoted(error)
    if not name:
        return None
    stmts = parse_imports(text)
    for s in stmts:
        # `import { type X }`: drop the modifier.
        item = next((n for n in s.names if n.local == name and n.is_type), None)
        if item and not s.type_only:
            item.is_type = False
            return _replace_spans(
                text, [(s.start, s.end, s.render())]
            ), f"`{name}` imported as a value"
        if not s.type_only:
            continue
        moved_default = s.default == name
        item = next((n for n in s.names if n.local == name), None)
        if not moved_default and item is None:
            continue
        # `import type { X }`: move X into a value import from the same module.
        moved: list[ImportName] = []  # the named import that moves, if it is not the default
        if moved_default:
            s.default = None
        else:
            assert item is not None  # checked above
            s.names.remove(item)
            item.is_type = False
            moved = [item]
        value = next(
            (v for v in stmts if v.spec == s.spec and not v.type_only and not v.namespace), None
        )
        if value is None:
            value = ImportStmt(
                s.start,
                s.end,
                s.spec,
                s.quote,
                default=name if moved_default else None,
                names=moved,
            )
            rest = s.render()
            new = f"{rest}\n{value.render()}" if rest else value.render()
            return _replace_spans(text, [(s.start, s.end, new)]), f"`{name}` imported as a value"
        if moved_default:
            if value.default:
                return None  # two default imports from one module: not a simple fix
            value.default = name
        else:
            value.names.extend(moved)
        return (
            _replace_spans(
                text, [(s.start, s.end, s.render()), (value.start, value.end, value.render())]
            ),
            f"`{name}` imported as a value",
        )
    return None


SHARED_TYPES = "src/types.ts"
REACT_VALUES = {
    "useState",
    "useEffect",
    "useLayoutEffect",
    "useMemo",
    "useCallback",
    "useRef",
    "useContext",
    "useReducer",
    "useId",
    "useTransition",
    "useDeferredValue",
    "useSyncExternalStore",
    "useImperativeHandle",
    "useActionState",
    "useOptimistic",
    "use",
    "createContext",
    "forwardRef",
    "memo",
    "lazy",
    "startTransition",
    "Fragment",
    "Suspense",
    "StrictMode",
}
REACT_TYPES = {
    "ReactNode",
    "ReactElement",
    "FC",
    "PropsWithChildren",
    "ComponentProps",
    "CSSProperties",
    "Dispatch",
    "SetStateAction",
    "ChangeEvent",
    "FormEvent",
    "RefObject",
}


def module_spec(path: str) -> str:
    """`src/components/Card.tsx` -> `@/components/Card`; `src/ui/index.ts` -> `@/ui`."""
    spec = "@/" + posixpath.splitext(path.removeprefix("src/"))[0]
    return spec.removesuffix("/index")


def _quote_style(stmts: list[ImportStmt]) -> str:
    quotes = [s.quote for s in stmts]
    return "'" if quotes.count("'") > quotes.count('"') else '"'


def _add_import(
    ws: Workspace,
    path: str,
    text: str,
    name: str,
    *,
    module: str | None,
    spec: str,
    default: bool = False,
    is_type: bool = False,
) -> str:
    """Add `name` to an existing import of the same module if there is one, else a new line.

    `module` is the project file `spec` points to (None for packages), so `./types` and
    `@/types` count as the same module.
    """
    stmts = parse_imports(text)
    same = [
        s
        for s in stmts
        if (resolve_module(ws, path, s.spec) == module if module else s.spec == spec)
        and not s.namespace
    ]
    for s in same:
        if default:
            if s.default is None and not s.type_only:
                s.default = name
                return _replace_spans(text, [(s.start, s.end, s.render())])
        elif s.type_only == is_type or not s.type_only:
            # a type joins an `import type {…}` as is, or a value import as `type X`
            s.names.append(ImportName(name, name, is_type and not s.type_only))
            return _replace_spans(text, [(s.start, s.end, s.render())])
    q = _quote_style(stmts)
    clause = name if default else "{ " + name + " }"
    return add_imports(text, f"import {'type ' if is_type else ''}{clause} from {q}{spec}{q};")


def fix_missing_name(ws: Workspace, path: str, text: str, error: dict):
    """TS2304/TS2552: a name used but never imported. Imported only when there is exactly one
    place it can come from: React, or a single project file (`src/types.ts` wins for shared
    types). TypeScript's own "Did you mean" suggestion is ignored: it is often a DOM global."""
    name = _first_quoted(error)
    if not name or not name.isidentifier():
        return None
    if any(n.local == name for s in parse_imports(text) for n in s.names) or any(
        name in (s.default, s.namespace) for s in parse_imports(text)
    ):
        return None  # already imported: the error has another cause
    if name in REACT_VALUES or name in REACT_TYPES:
        new = _add_import(
            ws, path, text, name, module=None, spec="react", is_type=name in REACT_TYPES
        )
        return new, f"imported `{name}` from react"
    found: list[tuple[str, str]] = []  # (file, "default" | "value" | "type")
    for other in ws.source_files():
        if other == path or not other.endswith(SOURCE_SUFFIXES):
            continue
        try:
            ex = module_exports(ws.read(other))
        except (OSError, ValueError):
            continue
        if name in ex.types:
            found.append((other, "type"))
        elif name in ex.values:
            found.append((other, "value"))
        elif ex.default == name:
            found.append((other, "default"))
    if len(found) > 1:
        found = [f for f in found if f[0] == SHARED_TYPES]
    if len(found) != 1:
        return None  # unknown (a typo?) or ambiguous: leave it to the Fixer
    other, kind = found[0]
    spec = module_spec(other)
    new = _add_import(
        ws,
        path,
        text,
        name,
        module=other,
        spec=spec,
        default=kind == "default",
        is_type=kind == "type",
    )
    return new, f"imported `{name}` from {spec}"


_NO_MEMBER_RE = re.compile(r"has no exported member '([^']+)'")


def _import_at_line(text: str, line: int) -> ImportStmt | None:
    """The import statement that contains the error's line (imports can span lines)."""
    if line < 1:
        return None
    offset = sum(len(row) + 1 for row in text.split("\n")[: line - 1])
    return next((s for s in parse_imports(text) if s.start <= offset <= s.end), None)


def fix_import_kind(ws: Workspace, path: str, text: str, error: dict):
    """TS2614: `import { X }` of a default export -> `import X`.
    TS2613: `import X` from a module with no default export but a named X -> `import { X }`.

    The statement is found by the error's line and the module's real exports are checked, so
    the fix is made only when the module exports the name the other way.
    """
    stmt = _import_at_line(text, int(error.get("line") or 0))
    if stmt is None:
        return None
    module = resolve_module(ws, path, stmt.spec)
    if module is None:
        return None
    try:
        ex = module_exports(ws.read(module))
    except (OSError, ValueError):
        return None
    message = str(error.get("message", "")).split("\n")[0]
    if error_code(error) == "TS2614":
        m = _NO_MEMBER_RE.search(message)
        item = m and next((n for n in stmt.names if n.imported == m.group(1)), None)
        if not item or stmt.default is not None or item.imported in ex.names():
            return None
        if ex.default != item.imported and not (
            ex.has_default and "import " + item.local in message
        ):
            return None  # the default export is something else: not a simple rename
        stmt.names.remove(item)
        stmt.default = item.local
        return (
            _replace_spans(text, [(stmt.start, stmt.end, stmt.render())]),
            f"`{item.local}` imported as the default export of {stmt.spec}",
        )
    name = stmt.default
    if not name or ex.has_default or name not in ex.names():
        return None
    stmt.default = None
    stmt.names.insert(0, ImportName(name, name, name in ex.types and not stmt.type_only))
    return (
        _replace_spans(text, [(stmt.start, stmt.end, stmt.render())]),
        f"`{name}` imported as a named export of {stmt.spec}",
    )


def _is_local(spec: str) -> bool:
    return spec.startswith(("@/", "./", "../"))


def _imports_of(text: str, spec: str) -> list[ImportStmt]:
    return [s for s in parse_imports(text) if s.spec == spec]


def _provides(ex: Exports, stmt: ImportStmt) -> bool:
    """True if a module with these exports satisfies everything `stmt` imports."""
    if stmt.namespace:
        return False
    if stmt.default is not None and ex.default != stmt.default:
        return False
    for n in stmt.names:
        is_type = n.is_type or stmt.type_only
        if n.imported not in (ex.names() if is_type else ex.values):
            return False
    return stmt.default is not None or bool(stmt.names)


def fix_missing_module(ws: Workspace, path: str, text: str, error: dict):
    """TS2307 for a project path: point the import at the one existing file that exports every
    name it imports (the Coder guessed the path, e.g. `@/utils` for `src/lib/format.ts`).
    When no single file does, the Fixer gets a note instead (missing_module_notes)."""
    spec = _first_quoted(error)
    if not spec or not _is_local(spec) or resolve_module(ws, path, spec):
        return None
    stmts = _imports_of(text, spec)
    if not stmts:
        return None
    candidates = []
    for other in ws.source_files():
        if other == path or not other.endswith(SOURCE_SUFFIXES):
            continue
        try:
            ex = module_exports(ws.read(other))
        except (OSError, ValueError):
            continue
        if all(_provides(ex, s) for s in stmts):
            candidates.append(other)
    if len(candidates) != 1:
        return None
    new_spec = module_spec(candidates[0])
    edits = []
    for s in stmts:
        s.spec = new_spec
        edits.append((s.start, s.end, s.render()))
    return _replace_spans(text, edits), f"import from {new_spec} (was {spec}, which does not exist)"


def _missing_target(path: str, spec: str) -> str:
    base = (
        ("src/" + spec[2:])
        if spec.startswith("@/")
        else posixpath.normpath(posixpath.join(posixpath.dirname(path), spec))
    )
    return base if posixpath.splitext(base)[1] in SOURCE_SUFFIXES else base + ".ts"


def missing_module_notes(ws: Workspace, errors: list[dict]) -> str:
    """For each project module that is imported but does not exist: the file to create, the
    names it must export and who imports them, so the Fixer can write it in one go."""
    needed: dict[str, dict] = {}  # target path -> {"spec", "default", "values", "types", "by"}
    for error in errors:
        if error_code(error) != "TS2307":
            continue
        path, spec = error.get("file") or "", _first_quoted(error)
        if not spec or not _is_local(spec) or not path:
            continue
        try:
            text = ws.read(path)
        except (OSError, ValueError):
            continue
        if resolve_module(ws, path, spec):
            continue
        entry = needed.setdefault(
            _missing_target(path, spec),
            {"spec": spec, "default": set(), "values": set(), "types": set(), "by": []},
        )
        if path not in entry["by"]:
            entry["by"].append(path)
        for s in _imports_of(text, spec):
            if s.default:
                entry["default"].add(s.default)
            for n in s.names:
                entry["types" if (n.is_type or s.type_only) else "values"].add(n.imported)
    lines = []
    for target, e in needed.items():
        exports = (
            [f"default {d}" for d in sorted(e["default"])]
            + sorted(e["values"])
            + [f"type {t}" for t in sorted(e["types"])]
        )
        lines.append(
            f"- `{e['spec']}` does not exist. Create `{target}` exporting: "
            f"{', '.join(exports) or '(nothing imported by name)'}. "
            f"Imported by: {', '.join(e['by'])}."
        )
    if not lines:
        return ""
    return (
        "Missing modules (no existing file exports these names, so write the file as a "
        "<file> block, matching how the importers use each name):\n" + "\n".join(lines)
    )


RULES: dict[str, Rule] = {
    "TS2307": fix_missing_module,
    "TS2613": fix_import_kind,
    "TS2614": fix_import_kind,
    "TS1361": fix_type_only_value_import,
    "TS2304": fix_missing_name,
    "TS2552": fix_missing_name,
}


def autofix(ws: Workspace, errors: list[dict]) -> AutofixResult:
    """Fix the build errors that have exactly one safe answer, without a model.

    Each rule re-reads the file, so several errors in one file are fixed one after another.
    """
    result = AutofixResult()
    for error in errors:
        rule = RULES.get(error_code(error))
        path = error.get("file") or ""
        if (
            rule is None
            or not path.startswith("src/")
            or path in _UNEDITABLE
            or not path.endswith(SOURCE_SUFFIXES)
        ):
            continue
        try:
            text = ws.read(path)
        except (OSError, ValueError):
            continue
        out = rule(ws, path, text, error)
        if out is None or out[0] == text:
            continue
        new, note = out
        result.backup.setdefault(path, text)
        ws.write(path, new)
        result.notes.append(f"{path}: {note}")
    return result
