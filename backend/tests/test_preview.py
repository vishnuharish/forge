"""The preview manager, with stand-ins for npm and Vite: a tiny server takes Vite's place."""

import asyncio
import socket
import sys
import time
from pathlib import Path

import pytest

from app.config import get_settings
from app.runtime import preview
from app.runtime.workspace import Workspace

# Listens on the port it is given, like `vite --port N`, and prints a line to the log.
FAKE_VITE = """
import socket, sys, time
s = socket.socket()
s.bind(("127.0.0.1", int(sys.argv[1])))
s.listen()
print("VITE ready", flush=True)
time.sleep(60)
"""
CRASHING_VITE = "import sys; print('Error: Cannot find module vite', flush=True); sys.exit(1)"

real_exec = asyncio.create_subprocess_exec


class FakeTools:
    """Replaces npm and npx: npm installs instantly (or fails), npx runs a fake Vite."""

    def __init__(self, vite: str = FAKE_VITE, install_ok: bool = True):
        self.vite, self.install_ok = vite, install_ok
        self.npm_calls: list[tuple[str, ...]] = []

    async def exec(self, program, *args, cwd, **kwargs):
        if program == "npm":
            self.npm_calls.append(args)
            if not self.install_ok:
                return await real_exec(
                    sys.executable, "-c", "print('ERESOLVE'); exit(1)", cwd=cwd, **kwargs
                )
            installed = Path(cwd) / "node_modules"
            installed.mkdir(exist_ok=True)
            (installed / ".package-lock.json").write_text("{}")
            return await real_exec(sys.executable, "-c", "pass", cwd=cwd, **kwargs)
        port = args[args.index("--port") + 1]
        return await real_exec(sys.executable, "-c", self.vite, port, cwd=cwd, **kwargs)


async def eventually(condition, timeout: float = 5) -> None:
    """Wait for something another task or process does, without a fixed sleep."""
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        assert asyncio.get_running_loop().time() < deadline, "timed out"
        await asyncio.sleep(0.02)


@pytest.fixture
def tools(monkeypatch):
    fake = FakeTools()
    monkeypatch.setattr(preview.asyncio, "create_subprocess_exec", fake.exec)
    # Ports away from the real previews (5200-5299), in case Forge is running.
    monkeypatch.setenv("PREVIEW_PORT_START", "5390")
    monkeypatch.setenv("PREVIEW_PORT_END", "5399")
    get_settings.cache_clear()
    return fake


@pytest.fixture
async def manager(tools):
    m = preview.PreviewManager()
    yield m
    await m.stop_all()


@pytest.fixture
def project_id():
    Workspace("p1").create_from_template()
    return "p1"


async def test_a_preview_installs_once_then_runs_on_a_free_port(manager, tools, project_id):
    srv = await manager.start(project_id)
    assert srv.status == "running"
    assert 5390 <= srv.port <= 5399
    assert srv.url == f"http://localhost:{srv.port}/"
    assert tools.npm_calls == [("install", "--no-audit", "--no-fund", "--loglevel=error")]
    await eventually(lambda: "VITE ready" in srv.log_tail)


async def test_starting_a_running_preview_reuses_it(manager, project_id):
    first = await manager.start(project_id)
    process = first.process
    again = await manager.start(project_id)
    assert again.process is process


async def test_stopping_ends_the_dev_server(manager, project_id):
    srv = await manager.start(project_id)
    process = srv.process
    stopped = await manager.stop(project_id)
    assert (stopped.status, stopped.port, stopped.url) == ("stopped", None, None)
    assert process.returncode is not None


async def test_a_dev_server_that_does_not_start_reports_its_output(manager, tools, project_id):
    tools.vite = CRASHING_VITE
    srv = await manager.start(project_id)
    assert srv.status == "error"
    assert "did not start" in srv.error and "Cannot find module vite" in srv.error


async def test_a_dev_server_that_dies_later_shows_as_an_error(manager, project_id):
    srv = await manager.start(project_id)
    srv.process.kill()
    await srv.process.wait()
    assert manager.get(project_id).status == "error"
    assert "dev server exited" in manager.get(project_id).error


async def test_a_failed_npm_install_is_reported(manager, tools, project_id):
    tools.install_ok = False
    srv = await manager.start(project_id)
    assert srv.status == "error"
    assert "npm install failed" in srv.error and "ERESOLVE" in srv.error


async def test_a_project_without_files_cannot_be_previewed(manager):
    with pytest.raises(FileNotFoundError):
        await manager.start("missing")


async def test_only_valid_package_names_are_installed(manager, tools, project_id):
    await manager.add_dependencies(
        project_id, ["recharts", "@tanstack/react-query@5", "rm -rf /", ""]
    )
    assert tools.npm_calls[-1][:3] == ("install", "recharts", "@tanstack/react-query@5")
    assert "rm -rf /" not in tools.npm_calls[-1]


async def test_nothing_is_installed_when_no_name_is_valid(manager, tools, project_id):
    assert await manager.add_dependencies(project_id, ["; curl evil"]) == ""
    assert tools.npm_calls == []


async def test_idle_previews_are_stopped(manager, project_id, monkeypatch):
    monkeypatch.setenv("PREVIEW_IDLE_MINUTES", "0")
    get_settings.cache_clear()
    srv = await manager.start(project_id)
    real_sleep = asyncio.sleep
    rounds = 0

    async def quick_sleep(_seconds):  # the reaper checks once a minute; don't wait for it
        nonlocal rounds
        rounds += 1
        if rounds > 1:
            raise asyncio.CancelledError
        await real_sleep(0.01)

    monkeypatch.setattr(preview.asyncio, "sleep", quick_sleep)
    await manager._reap_idle()
    assert srv.status == "stopped"


def test_port_free_answers_instantly():
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        port = srv.getsockname()[1]
        start = time.monotonic()
        assert not preview._port_free(port)  # a listener -> taken
    assert preview._port_free(port)  # closed -> free, without waiting on a connect
    assert time.monotonic() - start < 1
