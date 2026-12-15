"""Git history helpers: commit messages, and git commands that are cancelled."""

import asyncio

import pytest

from app.runtime import history
from app.runtime.history import request_commit_message
from app.runtime.workspace import Workspace
from tests.support import needs_git


@pytest.fixture
def ws():
    w = Workspace("p1")
    w.create_from_template()
    return w


def test_request_commit_message_is_one_short_line():
    assert request_commit_message("Edit", "  make it blue\nand bigger ") == "Edit: make it blue"
    assert request_commit_message("Build", "") == "Build: changes"
    long = request_commit_message("Build", "x" * 200)
    assert len(long) == 72 and long.endswith("...")


async def test_a_cancelled_git_command_finishes_before_the_lock_is_released(ws, monkeypatch):
    started = []
    real_exec = asyncio.create_subprocess_exec

    async def slow_git(*args, **kwargs):  # stands in for a git command that takes a while
        proc = await real_exec("sleep", "0.3", **kwargs)
        started.append(proc)
        return proc

    monkeypatch.setattr(history.asyncio, "create_subprocess_exec", slow_git)
    task = asyncio.create_task(history._git(ws, "add", "-A"))
    while not started:
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    # It ran to the end (not killed mid-write, which would leave .git/index.lock behind).
    assert started[0].returncode == 0


async def test_a_cancelled_git_command_with_a_lot_of_output_still_exits(ws, monkeypatch):
    started = []
    real_exec = asyncio.create_subprocess_exec

    async def chatty_git(*args, **kwargs):  # more output than a pipe holds (64 KB)
        proc = await real_exec("sh", "-c", "sleep 0.2; head -c 300000 /dev/zero", **kwargs)
        started.append(proc)
        return proc

    monkeypatch.setattr(history.asyncio, "create_subprocess_exec", chatty_git)
    task = asyncio.create_task(history._git(ws, "log"))
    while not started:
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 5)
    assert started[0].returncode == 0


@needs_git
async def test_each_commit_holds_its_files_and_an_empty_one_is_skipped():
    ws = Workspace("hist1")
    ws.create_from_template()
    await history.init_repo(ws)
    ws.write("src/components/TodoList.tsx", "export const x = 1;\n")
    msg = history.file_commit_message("src/components/TodoList.tsx", "list of todos", True)
    assert msg == "Add TodoList component"
    assert await history.commit(ws, msg, ["src/components/TodoList.tsx"])
    assert not await history.commit(ws, "nothing changed")
    log = await history.log_entries(ws)
    assert [c["message"] for c in log] == ["Add TodoList component", "Initial commit from template"]
    assert log[0]["files"] == ["src/components/TodoList.tsx"]
    assert ".git" not in " ".join(ws.list_files())
