"""Turns a streaming LLM response into live 'typing' events for the code editor.

For <file> blocks the editor receives the file as it is written. For <edit> blocks it receives
the original file with the SEARCH/REPLACE edits applied so far, so the UI can show the cursor
jumping to the changed spot, deleting the old lines and typing the new ones.

With human imitation off the agents use `SilentStreamer`: no live typing. It still announces
each file (`file_start` with `live: false` and no `base`) so the chat timeline can show which
file is being written; the editor ignores those and gets the finished files from `file_written`.
"""

from langchain_core.runnables import RunnableConfig

from ..llm.parsing import apply_edits, current_block, parse_edits, partial_file_body
from ..runtime.workspace import Workspace, WorkspaceError
from .common import Emit, human_imitation


class LiveStreamer:
    """Called with the response so far on every flush; sends the file being written (or the
    original with the edits so far) to the editor, once per change."""

    def __init__(self, ws: Workspace, emit: Emit, agent: str):
        self.ws, self.emit, self.agent = ws, emit, agent
        self.current: str | None = None
        self.bases: dict[str, str] = {}  # path -> the file before this response changed it
        self.last_sent = ""

    def base(self, path: str) -> str:
        """The file as it was when the agent started on it ("" for a new file)."""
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
        await self.emit(
            {"type": "file_start", "agent": self.agent, "path": path, "base": self.base(path)}
        )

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
            await self.emit(
                {"type": "file_stream", "agent": self.agent, "path": path, "content": content}
            )


class SilentStreamer:
    """Same interface as `LiveStreamer`, for runs with human imitation off: it announces each
    file for the timeline but sends no file contents."""

    def __init__(self, ws: Workspace, emit: Emit, agent: str):
        self.ws, self.emit, self.agent = ws, emit, agent
        self.current: str | None = None

    async def start(self, path: str) -> None:
        if path == self.current:
            return
        self.current = path
        await self.emit({"type": "file_start", "agent": self.agent, "path": path, "live": False})

    async def __call__(self, text: str) -> None:
        block = current_block(text)  # the Fixer may move on to another file mid-response
        if not block:
            return
        path = block[1]
        try:
            self.ws.resolve(path)
        except WorkspaceError:
            return
        await self.start(path)


def make_streamer(
    ws: Workspace, emit: Emit, agent: str, config: RunnableConfig
) -> LiveStreamer | SilentStreamer:
    """Live typing when the run imitates a human coder, otherwise file announcements only."""
    if human_imitation(config):
        return LiveStreamer(ws, emit, agent)
    return SilentStreamer(ws, emit, agent)
