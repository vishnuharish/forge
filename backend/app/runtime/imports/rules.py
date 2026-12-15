"""Fixes for one build error each, used when there is exactly one safe answer.

A rule gets (workspace, path, file text, error) and returns (new text, note), or None when it
has no single safe answer.
"""

import posixpath
import re
from collections.abc import Callable

from ...llm.parsing import add_imports
from ..builder import error_code
from ..workspace import Workspace
from .exports import SOURCE_SUFFIXES, module_exports, resolve_module
from .statements import ImportName, ImportStmt, parse_imports, replace_spans

Rule = Callable[[Workspace, str, str, dict], "tuple[str, str] | None"]

_QUOTED_RE = re.compile(r"'([^']+)'")


def quoted_name(error: dict) -> str | None:
    m = _QUOTED_RE.search(str(error.get("message", "")).split("\n")[0])
    return m.group(1) if m else None


def fix_type_only_value_import(_ws: Workspace, _path: str, text: str, error: dict):
    """TS1361: a value (hook, component, function) imported with `import type`."""
    name = quoted_name(error)
    if not name:
        return None
    stmts = parse_imports(text)
    for s in stmts:
        # `import { type X }`: drop the modifier.
        item = next((n for n in s.names if n.local == name and n.is_type), None)
        if item and not s.type_only:
            item.is_type = False
            return replace_spans(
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
            return replace_spans(text, [(s.start, s.end, new)]), f"`{name}` imported as a value"
        if moved_default:
            if value.default:
                return None  # two default imports from one module: not a simple fix
            value.default = name
        else:
            value.names.extend(moved)
        return (
            replace_spans(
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
                return replace_spans(text, [(s.start, s.end, s.render())])
        elif s.type_only == is_type or not s.type_only:
            # a type joins an `import type {…}` as is, or a value import as `type X`
            s.names.append(ImportName(name, name, is_type and not s.type_only))
            return replace_spans(text, [(s.start, s.end, s.render())])
    q = _quote_style(stmts)
    clause = name if default else "{ " + name + " }"
    return add_imports(text, f"import {'type ' if is_type else ''}{clause} from {q}{spec}{q};")


def fix_missing_name(ws: Workspace, path: str, text: str, error: dict):
    """TS2304/TS2552: a name used but never imported. Imported only when there is exactly one
    place it can come from: React, or a single project file (`src/types.ts` wins for shared
    types). TypeScript's own "Did you mean" suggestion is ignored: it is often a DOM global."""
    name = quoted_name(error)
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
            replace_spans(text, [(stmt.start, stmt.end, stmt.render())]),
            f"`{item.local}` imported as the default export of {stmt.spec}",
        )
    name = stmt.default
    if not name or ex.has_default or name not in ex.names():
        return None
    stmt.default = None
    stmt.names.insert(0, ImportName(name, name, name in ex.types and not stmt.type_only))
    return (
        replace_spans(text, [(stmt.start, stmt.end, stmt.render())]),
        f"`{name}` imported as a named export of {stmt.spec}",
    )
