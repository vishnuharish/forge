"""Lenient parsing of LLM output. Built for small local models that drift from the format.

Modules:
- cleanup: thinking blocks, code fences, paths
- files: <file>, <dependency> and <delete> blocks
- edits: <edit> SEARCH/REPLACE blocks and applying them
- streaming: the block being written right now, for live typing
- json_output: JSON in a reply
"""

from .cleanup import strip_fence, strip_thinking
from .edits import EditBlock, EditError, add_imports, apply_edit, apply_edits, parse_edits
from .files import ParsedFile, parse_deletes, parse_dependencies, parse_files
from .json_output import extract_json
from .streaming import current_block, partial_file_body

__all__ = [
    "EditBlock",
    "EditError",
    "ParsedFile",
    "add_imports",
    "apply_edit",
    "apply_edits",
    "current_block",
    "extract_json",
    "parse_deletes",
    "parse_dependencies",
    "parse_edits",
    "parse_files",
    "partial_file_body",
    "strip_fence",
    "strip_thinking",
]
