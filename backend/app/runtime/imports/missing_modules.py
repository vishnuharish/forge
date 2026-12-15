"""Imports of project modules that do not exist: repoint them, or tell the Fixer what to write."""

import posixpath

from ..builder import error_code
from ..workspace import Workspace
from .exports import SOURCE_SUFFIXES, Exports, module_exports, resolve_module
from .rules import module_spec, quoted_name
from .statements import ImportStmt, parse_imports, replace_spans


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
    spec = quoted_name(error)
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
    return replace_spans(text, edits), f"import from {new_spec} (was {spec}, which does not exist)"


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
        path, spec = error.get("file") or "", quoted_name(error)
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
