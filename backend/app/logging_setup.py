"""Logging: console + rotating files under backend/logs/.

- logs/forge.log   every app log line (agents, LLM calls, builds, errors)
- logs/llm_io.log  full prompts and responses, only when LOG_LLM_IO=true

Each line carries the project id and the run id of the run that produced it (via context
variables), so interleaved runs and parallel coders can be told apart, and the timeline's
"run" label finds a run's lines: grep forge.log for it.
"""

import contextvars
import logging
import re
from logging.handlers import RotatingFileHandler

from .config import Settings

current_project: contextvars.ContextVar[str] = contextvars.ContextVar(
    "current_project", default="-"
)
current_run: contextvars.ContextVar[str] = contextvars.ContextVar("current_run", default="-")

FORMAT = "%(asctime)s %(levelname)-7s [%(project)s %(run)s] %(name)s: %(message)s"
MAX_BYTES = 5 * 1024 * 1024
BACKUPS = 5

llm_io_log = logging.getLogger("forge.llm_io")

# Requests the UI makes every few seconds; they drown out everything else.
_POLL_RE = re.compile(r'"GET /api/projects/[^/ ]+/(preview|files|file\?)[^"]*" 200')


class _RunFilter(logging.Filter):
    """Adds the current run's project and run id to each record, for FORMAT."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.project = current_project.get()
        record.run = current_run.get()
        return True


class _DropPolling(logging.Filter):
    """Leaves out the access-log lines of the UI's polling requests (see _POLL_RE)."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not _POLL_RE.search(record.getMessage())


def _file_handler(path, level: int) -> RotatingFileHandler:
    """A log file that rolls over at MAX_BYTES, keeping BACKUPS old files."""
    h = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    h.setLevel(level)
    h.setFormatter(logging.Formatter(FORMAT))
    h.addFilter(_RunFilter())
    return h


def setup_logging(s: Settings) -> None:
    """Console and forge.log for everything; llm_io.log only when LOG_LLM_IO is on."""
    level = getattr(logging, s.log_level.upper(), logging.INFO)
    s.log_dir.mkdir(parents=True, exist_ok=True)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(FORMAT))
    console.addFilter(_RunFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)
    root.addHandler(console)
    root.addHandler(_file_handler(s.log_dir / "forge.log", level))

    # One line per HTTP call to the model servers is redundant with our own LLM log lines.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").addFilter(_DropPolling())

    llm_io_log.handlers.clear()
    llm_io_log.propagate = False
    if s.log_llm_io:
        llm_io_log.setLevel(logging.DEBUG)
        llm_io_log.addHandler(_file_handler(s.log_dir / "llm_io.log", logging.DEBUG))
    else:
        llm_io_log.setLevel(logging.CRITICAL + 1)
