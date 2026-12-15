"""Manages one Vite dev server per project."""

import asyncio
import contextlib
import logging
import re
import socket
import time
from dataclasses import dataclass, field

from ..config import get_settings
from .workspace import Workspace

log = logging.getLogger(__name__)

_PKG_NAME_RE = re.compile(r"^(@[a-z0-9][\w.\-]*/)?[a-z0-9][\w.\-]*(@[\w.\-^~]+)?$")


@dataclass
class PreviewServer:
    project_id: str
    port: int | None = None
    process: asyncio.subprocess.Process | None = None
    status: str = "stopped"  # stopped | installing | starting | running | error
    error: str = ""
    last_used: float = field(default_factory=time.monotonic)
    log_tail: list[str] = field(default_factory=list)
    # Keeps the task that reads the dev server's output alive (asyncio holds tasks weakly).
    log_reader: asyncio.Task[None] | None = None

    @property
    def url(self) -> str | None:
        return f"http://localhost:{self.port}/" if self.port and self.status == "running" else None

    def to_dict(self) -> dict:
        return {"status": self.status, "url": self.url, "port": self.port, "error": self.error}


def _port_free(port: int) -> bool:
    """True if nothing is listening on 127.0.0.1:port.

    Test by binding, not connecting: binding answers instantly, while connecting to a closed
    port can hang for ~2 minutes (WSL mirrored networking drops it instead of refusing),
    which would block the whole event loop and the server's shutdown.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
        return True


class PreviewManager:
    def __init__(self) -> None:
        self.servers: dict[str, PreviewServer] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._reaper: asyncio.Task | None = None

    def _lock(self, project_id: str) -> asyncio.Lock:
        return self._locks.setdefault(project_id, asyncio.Lock())

    def get(self, project_id: str) -> PreviewServer:
        srv = self.servers.setdefault(project_id, PreviewServer(project_id))
        if srv.process and srv.process.returncode is not None and srv.status == "running":
            srv.status, srv.error = "error", "dev server exited:\n" + "\n".join(srv.log_tail[-20:])
        srv.last_used = time.monotonic()
        return srv

    def _alloc_port(self) -> int:
        s = get_settings()
        used = {srv.port for srv in self.servers.values() if srv.port and srv.status != "stopped"}
        for port in range(s.preview_port_start, s.preview_port_end + 1):
            if port not in used and _port_free(port):
                return port
        raise RuntimeError("no free preview ports")

    async def _npm(self, ws: Workspace, *args: str) -> tuple[int, str]:
        proc = await asyncio.create_subprocess_exec(
            "npm",
            *args,
            "--no-audit",
            "--no-fund",
            "--loglevel=error",
            cwd=str(ws.root),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        return proc.returncode or 0, out.decode(errors="replace")

    async def ensure_installed(self, project_id: str) -> None:
        async with self._lock(project_id):
            await self._install_unlocked(project_id)

    async def _install_unlocked(self, project_id: str) -> None:
        ws = Workspace(project_id)
        if (ws.root / "node_modules" / ".package-lock.json").exists():
            return
        srv = self.get(project_id)
        prev = srv.status
        srv.status = "installing"
        code, out = await self._npm(ws, "install")
        if code != 0:
            srv.status, srv.error = "error", f"npm install failed:\n{out[-2000:]}"
            raise RuntimeError(srv.error)
        srv.status = prev

    async def add_dependencies(self, project_id: str, packages: list[str]) -> str:
        pkgs = [p for p in packages if _PKG_NAME_RE.match(p)]
        if not pkgs:
            return ""
        async with self._lock(project_id):
            await self._install_unlocked(project_id)
            code, out = await self._npm(Workspace(project_id), "install", *pkgs)
            return "" if code == 0 else out[-1500:]

    async def start(self, project_id: str) -> PreviewServer:
        async with self._lock(project_id):
            srv = self.get(project_id)
            if srv.status == "running" and srv.process and srv.process.returncode is None:
                return srv
            ws = Workspace(project_id)
            if not ws.exists():
                raise FileNotFoundError(project_id)
            srv.error = ""
            try:
                await self._install_unlocked(project_id)
            except RuntimeError:
                return srv
            srv.status = "starting"
            srv.port = self._alloc_port()
            srv.log_tail = []
            srv.process = await asyncio.create_subprocess_exec(
                "npx",
                "--no-install",
                "vite",
                "--port",
                str(srv.port),
                "--strictPort",
                "--host",
                "127.0.0.1",
                cwd=str(ws.root),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            srv.log_reader = asyncio.create_task(self._pump_logs(srv))
            if await self._wait_ready(srv):
                srv.status = "running"
            else:
                srv.status = "error"
                await self._kill(srv)
                await self._finish_reading_logs(srv)  # its last lines usually say why
                srv.error = "dev server did not start:\n" + "\n".join(srv.log_tail[-20:])
            self._ensure_reaper()
            return srv

    async def _pump_logs(self, srv: PreviewServer) -> None:
        proc = srv.process
        assert proc and proc.stdout
        async for raw in proc.stdout:
            srv.log_tail.append(raw.decode(errors="replace").rstrip())
            del srv.log_tail[:-200]

    async def _finish_reading_logs(self, srv: PreviewServer) -> None:
        """Wait (briefly) until the output of a dev server that has ended is all in the log."""
        if srv.log_reader:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(srv.log_reader), 2)

    async def _wait_ready(self, srv: PreviewServer, timeout: float = 30) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if srv.process is None or srv.process.returncode is not None:
                return False
            if srv.port is not None and not _port_free(srv.port):  # something is listening
                return True
            await asyncio.sleep(0.3)
        return False

    async def _kill(self, srv: PreviewServer) -> None:
        if srv.process and srv.process.returncode is None:
            srv.process.terminate()
            try:
                await asyncio.wait_for(srv.process.wait(), 5)
            except TimeoutError:
                srv.process.kill()
        srv.process = None

    async def stop(self, project_id: str) -> PreviewServer:
        srv = self.get(project_id)
        await self._kill(srv)
        srv.status, srv.port = "stopped", None
        return srv

    async def stop_all(self) -> None:
        if self._reaper:
            self._reaper.cancel()
        for pid in list(self.servers):
            await self.stop(pid)

    def _ensure_reaper(self) -> None:
        if self._reaper is None or self._reaper.done():
            self._reaper = asyncio.create_task(self._reap_idle())

    async def _reap_idle(self) -> None:
        idle = get_settings().preview_idle_minutes * 60
        with contextlib.suppress(asyncio.CancelledError):
            while True:
                await asyncio.sleep(60)
                now = time.monotonic()
                for srv in list(self.servers.values()):
                    if srv.status == "running" and now - srv.last_used > idle:
                        log.info("stopping idle preview %s", srv.project_id)
                        await self.stop(srv.project_id)


preview_manager = PreviewManager()
