"""Import statements: parsed into their parts, changed, and written back."""

import re
from dataclasses import dataclass, field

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


def replace_spans(text: str, edits: list[tuple[int, int, str]]) -> str:
    """Apply (start, end, replacement) edits; an empty replacement also drops its newline."""
    for start, end, new in sorted(edits, reverse=True):
        if not new and text[end : end + 1] == "\n":
            end += 1
        text = text[:start] + new + text[end:]
    return text
