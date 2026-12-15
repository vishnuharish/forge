"""What each project file exports, and where an import points.

The Coder writes files one at a time, and small models often get the contract between them
wrong: a named import of a default export, a type used but never imported, a module that was
never written. These helpers read the real exports so the agents can be told them, and so
simple mismatches can be fixed without a model call.

Parsing is by regex, not a TypeScript parser: a construct it does not recognise only means a
name is missing from the list, never a wrong one.

Modules:
- exports: what a file exports, where an import points, the exports list for prompts
- statements: parsing and rewriting import statements
- rules: one fix per kind of build error (TS1361, TS2304/TS2552, TS2613/TS2614)
- missing_modules: imports of project files that do not exist (TS2307), and notes for the Fixer
- autofix: applies the rules to a build's errors
"""

from .autofix import AutofixResult, autofix
from .exports import Exports, exports_manifest, module_exports, resolve_module
from .missing_modules import missing_module_notes
from .statements import ImportName, ImportStmt, parse_imports

__all__ = [
    "AutofixResult",
    "Exports",
    "ImportName",
    "ImportStmt",
    "autofix",
    "exports_manifest",
    "missing_module_notes",
    "module_exports",
    "parse_imports",
    "resolve_module",
]
