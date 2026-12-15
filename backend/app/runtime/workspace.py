"""Per-project file storage with path sandboxing."""

import shutil
from pathlib import Path, PurePosixPath

from ..config import get_settings

IGNORED_DIRS = {"node_modules", "dist", ".git", ".vite"}
# Files the agents may not overwrite (dependencies go through <dependency/> tags).
PROTECTED_FILES = {"package.json", "package-lock.json"}
TEXT_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".css",
    ".html",
    ".md",
    ".svg",
    ".txt",
    ".cjs",
    ".mjs",
}


class WorkspaceError(ValueError):
    """A path or project id that is not allowed, or a protected file."""


class Workspace:
    """One project's folder. Every path from an agent or the API goes through `resolve`, so
    nothing outside the folder (or inside node_modules, .git…) can be read or written."""

    def __init__(self, project_id: str, root: Path | None = None):
        if not project_id or not project_id.replace("-", "").replace("_", "").isalnum():
            raise WorkspaceError(f"invalid project id: {project_id!r}")
        base = root or get_settings().workspace_dir
        self.root = (base / project_id).resolve()

    def exists(self) -> bool:
        return self.root.is_dir()

    def create_from_template(self, template_dir: Path | None = None) -> None:
        template = template_dir or get_settings().template_dir
        if self.root.exists():
            raise WorkspaceError("workspace already exists")
        shutil.copytree(template, self.root, ignore=shutil.ignore_patterns(*IGNORED_DIRS))

    def delete(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)

    def resolve(self, rel_path: str) -> Path:
        """Map a project-relative path to an absolute one, refusing escapes."""
        if not rel_path or "\x00" in rel_path:
            raise WorkspaceError("empty or invalid path")
        p = PurePosixPath(rel_path.replace("\\", "/").strip())
        if p.is_absolute() or ".." in p.parts:
            raise WorkspaceError(f"path escapes workspace: {rel_path}")
        if p.parts and p.parts[0] in IGNORED_DIRS:
            raise WorkspaceError(f"path not allowed: {rel_path}")
        full = (self.root / p).resolve()
        if full != self.root and self.root not in full.parents:
            raise WorkspaceError(f"path escapes workspace: {rel_path}")
        return full

    def exists_file(self, rel_path: str) -> bool:
        try:
            return self.resolve(rel_path).is_file()
        except WorkspaceError:
            return False

    def read(self, rel_path: str) -> str:
        return self.resolve(rel_path).read_text(encoding="utf-8")

    def write(self, rel_path: str, content: str) -> None:
        """Write a file, creating its folders. package.json and its lock file only change
        through npm, so they are refused here. Checked on the resolved path, so a variant
        such as "package.json " or "./package.json" is refused too."""
        full = self.resolve(rel_path)
        if full.name in PROTECTED_FILES:
            raise WorkspaceError(f"{rel_path} is protected")
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content, encoding="utf-8")

    def remove(self, rel_path: str) -> None:
        full = self.resolve(rel_path)
        if full.is_file():
            full.unlink()

    def list_files(self) -> list[str]:
        """Every text file of the project, sorted, without dependencies and build output."""
        out: list[str] = []
        if not self.root.exists():
            return out
        for path in self.root.rglob("*"):
            rel = path.relative_to(self.root)
            if any(part in IGNORED_DIRS for part in rel.parts):
                continue
            if path.is_file() and path.suffix in TEXT_SUFFIXES:
                out.append(rel.as_posix())
        return sorted(out)

    def source_files(self) -> list[str]:
        """Files under src/ — what agents usually care about."""
        return [f for f in self.list_files() if f.startswith("src/")]

    def snapshot(self, paths: list[str] | None = None, max_chars: int = 60_000) -> str:
        """Render files as <file> blocks for prompts, truncated to max_chars total."""
        chunks, total = [], 0
        for rel in paths if paths is not None else self.source_files():
            try:
                content = self.read(rel)
            except (OSError, WorkspaceError):
                continue
            block = f'<file path="{rel}">\n{content}\n</file>'
            if total + len(block) > max_chars:
                chunks.append(f"<!-- {rel} omitted (context limit) -->")
                continue
            chunks.append(block)
            total += len(block)
        return "\n\n".join(chunks)
