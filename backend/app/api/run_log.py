"""What a run writes to forge.log: one readable line per agent step, build result and warning.

Tokens and live-typing events are left out: they would bury everything else.
"""

import logging
import time

agent_log = logging.getLogger("forge.agents")

_QUIET = ("token", "progress", "file_stream", "file_start")


class RunLog:
    """Turns one run's events into log lines, with how long each agent took."""

    def __init__(self) -> None:
        self._started: dict[str, float] = {}  # agent -> when it started

    def event(self, event: dict) -> None:
        kind, agent = event["type"], event.get("agent", "")
        if kind == "agent_start":
            self._started[agent] = time.monotonic()
            agent_log.info("%s: started - %s", agent, event.get("label", ""))
        elif kind == "agent_end":
            self._agent_end(agent, event)
        elif kind == "file_written":
            agent_log.info("%s: wrote %s (%s lines)", agent, event.get("path"), event.get("lines"))
        elif kind == "build":
            self._build(event)
        elif kind == "status":
            agent_log.info("%s: %s", agent, event.get("message"))
        elif kind == "file_deleted":
            agent_log.info("deleted %s", event.get("path"))
        elif kind == "warning":
            agent_log.warning("%s", event.get("message"))
        elif kind == "error":
            agent_log.error("%s", event.get("message"))
        elif kind not in _QUIET:
            agent_log.debug("event %s", {k: v for k, v in event.items() if k != "content"})

    def _agent_end(self, agent: str, event: dict) -> None:
        took = time.monotonic() - self._started.pop(agent, time.monotonic())
        agent_log.info("%s: finished in %.1fs - %s", agent, took, event.get("detail", ""))
        if agent == "architect" and event.get("files"):
            for f in event["files"]:
                agent_log.info("  planned: %s", f.get("path", f) if isinstance(f, dict) else f)

    @staticmethod
    def _build(event: dict) -> None:
        if event.get("status") == "ok":
            agent_log.info("build: OK")
            return
        errors = event.get("errors", [])
        agent_log.warning("build: %d error(s)", len(errors))
        for e in errors:
            agent_log.warning(
                "  %s:%s %s",
                e.get("file") or "?",
                e.get("line") or "?",
                str(e.get("message", "")).split("\n")[0][:300],
            )
