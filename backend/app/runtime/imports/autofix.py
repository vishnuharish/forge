"""Apply the fix rules to a build's errors, without a model call."""

from dataclasses import dataclass, field

from ..builder import error_code
from ..workspace import Workspace
from .exports import SOURCE_SUFFIXES
from .missing_modules import fix_missing_module
from .rules import Rule, fix_import_kind, fix_missing_name, fix_type_only_value_import

_UNEDITABLE = {"src/main.tsx"}


@dataclass
class AutofixResult:
    backup: dict[str, str] = field(default_factory=dict)  # path -> content before the fixes
    notes: list[str] = field(default_factory=list)  # one line per fix, for the timeline and logs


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
