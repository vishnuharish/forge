"""The log lines a run writes to forge.log."""

import logging

from app.api.run_log import RunLog


def lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "forge.agents"]


def test_agent_steps_are_logged_with_how_long_they_took(caplog):
    caplog.set_level(logging.DEBUG, logger="forge.agents")
    log = RunLog()
    log.event({"type": "agent_start", "agent": "architect", "label": "Designing"})
    log.event(
        {
            "type": "agent_end",
            "agent": "architect",
            "detail": "2 file(s) planned",
            "files": [{"path": "src/types.ts"}, {"path": "src/App.tsx"}],
        }
    )
    out = lines(caplog)
    assert out[0] == "architect: started - Designing"
    assert out[1].startswith("architect: finished in ") and out[1].endswith(" - 2 file(s) planned")
    assert out[2:] == ["  planned: src/types.ts", "  planned: src/App.tsx"]


def test_a_failed_build_lists_its_errors(caplog):
    caplog.set_level(logging.DEBUG, logger="forge.agents")
    RunLog().event(
        {
            "type": "build",
            "status": "errors",
            "errors": [
                {
                    "file": "src/App.tsx",
                    "line": 3,
                    "message": "TS2304: Cannot find name 'x'.\nmore",
                },
                {"file": "", "line": 0, "message": "vite failed"},
            ],
        }
    )
    assert lines(caplog) == [
        "build: 2 error(s)",
        "  src/App.tsx:3 TS2304: Cannot find name 'x'.",
        "  ?:? vite failed",
    ]


def test_files_warnings_and_errors_are_logged(caplog):
    caplog.set_level(logging.DEBUG, logger="forge.agents")
    log = RunLog()
    log.event({"type": "file_written", "agent": "coder", "path": "src/App.tsx", "lines": 40})
    log.event({"type": "file_deleted", "path": "src/old.tsx"})
    log.event({"type": "status", "agent": "fixer", "message": "Asking for the complete file"})
    log.event({"type": "warning", "message": "Skipped src/x.tsx"})
    log.event({"type": "error", "message": "model went away"})
    log.event({"type": "build", "status": "ok"})
    assert lines(caplog) == [
        "coder: wrote src/App.tsx (40 lines)",
        "deleted src/old.tsx",
        "fixer: Asking for the complete file",
        "Skipped src/x.tsx",
        "model went away",
        "build: OK",
    ]


def test_streaming_events_are_not_logged(caplog):
    caplog.set_level(logging.DEBUG, logger="forge.agents")
    log = RunLog()
    for kind in ("token", "progress", "file_stream", "file_start"):
        log.event({"type": kind, "agent": "coder", "text": "x", "content": "x"})
    assert lines(caplog) == []
