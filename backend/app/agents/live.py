"""Turns a streaming LLM response into live 'typing' events for the code editor.

For <file> blocks the editor receives the file as it is written. For <edit> blocks it receives
the original file with the SEARCH/REPLACE edits applied so far, so the UI can show the cursor
jumping to the changed spot, deleting the old lines and typing the new ones.
"""

from ..llm.parsing import apply_edits, current_block, parse_edits, partial_file_body
from ..runtime.workspace import Workspace, WorkspaceError
from .common import Emit


class LiveStreamer:
    def __init__(self, ws: Workspace, emit: Emit, agent: str):
        self.ws, self.emit, self.agent = ws, emit, agent
        self.current: str | None = None
        self.bases: dict[str, str] = {}
        self.last_sent = ""

    def base(self, path: str) -> str:
        if path not in self.bases:
            try:
                self.bases[path] = self.ws.read(path)
            except (OSError, WorkspaceError):
                self.bases[path] = ""
        return self.bases[path]

    async def start(self, path: str) -> None:
        """Announce a file the agent is about to work on (shows it in the editor)."""
        if path == self.current:
            return
        self.current, self.last_sent = path, ""
        await self.emit({"type": "file_start", "agent": self.agent, "path": path,
                         "base": self.base(path)})

    async def __call__(self, text: str) -> None:
        block = current_block(text)
        if not block:
            return
        kind, path, body = block
        try:
            self.ws.resolve(path)
        except WorkspaceError:
            return
        await self.start(path)
        if kind == "file":
            content = partial_file_body(body)
        else:
            content = apply_edits(self.base(path), parse_edits(text).get(path, []), lenient=True)
        if content != self.last_sent:
            self.last_sent = content
            await self.emit({"type": "file_stream", "agent": self.agent, "path": path,
                             "content": content})
