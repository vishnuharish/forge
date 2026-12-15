"""Fakes and helpers shared by the pipeline tests: scripted models, a run helper, git checks."""

from langchain_core.language_models.fake_chat_models import FakeListChatModel
from pydantic import Field

from app.agents import graph as graph_mod
from app.runtime import history

PLAN = {
    "files": [
        {"path": "src/types.ts", "purpose": "types", "depends_on": []},
        {"path": "src/App.tsx", "purpose": "root", "depends_on": ["src/types.ts"]},
        {"path": "package.json", "purpose": "should be dropped", "depends_on": []},
    ],
    "delete": [],
    "dependencies": [],
}


def models(**responses):
    """A fake model per agent, each answering with its list of replies in turn."""
    return {agent: FakeListChatModel(responses=r) for agent, r in responses.items()}


async def run(ws, message, fakes, history=None, human_imitation=True, project_context=""):
    """Run the whole pipeline on `ws` with fake models; the final state and every event."""
    events: list[dict] = []

    async def emit(e):
        events.append(e)

    state = await graph_mod.run_build(
        ws.root.name,
        message,
        history or [],
        emit,
        {},
        fakes,
        project_context=project_context,
        human_imitation=human_imitation,
    )
    return state, events


class CapturingChat(FakeListChatModel):
    """A fake model that also keeps every prompt it was sent."""

    prompts: list = Field(default_factory=list)

    async def _astream(self, messages, *args, **kwargs):
        self.prompts.append("\n".join(str(m.content) for m in messages))
        async for chunk in super()._astream(messages, *args, **kwargs):
            yield chunk


class FailingCoder(FakeListChatModel):
    """Writes the first file, then the model call fails (a timeout, a dropped connection)."""

    async def _astream(self, messages, *args, **kwargs):
        if "src/App.tsx" in str(messages[-1].content).rsplit("Now write", 1)[-1]:
            raise ConnectionError("model went away")
        async for chunk in super()._astream(messages, *args, **kwargs):
            yield chunk


async def commit_log(ws, since: int = 0) -> list[tuple[str, list[str]]]:
    """(subject, files) for each commit, oldest first, skipping the first `since`."""
    entries = [(c["message"], sorted(c["files"])) for c in await history.log_entries(ws)]
    return list(reversed(entries))[since:]
