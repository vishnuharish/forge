# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Forge is a multi-agent app builder: a chat message goes through a LangGraph pipeline of LLM agents that write a React + Vite app into its own folder and git repo, type-check it, fix it, and serve a live preview. `backend/` is Python (FastAPI, LangGraph, SQLModel, run with uv); `frontend/` is React 19 + Vite + TypeScript 7 + Tailwind + zustand. `backend/CLAUDE.md` and `frontend/CLAUDE.md` hold the details for each side.

## Commands

```bash
scripts/check.sh            # every check; keeps going after a failure, exits 1 if any failed
scripts/check.sh --fix      # apply ruff/Biome safe fixes and formatting first

cd backend && uv run uvicorn app.main:app --reload --reload-dir app --port 8000
cd frontend && npm run dev  # http://localhost:5173, proxies /api and /ws to :8000

cd backend && uv run pytest tests/pipeline/test_fix_loop.py::test_a_fix_round_that_works_ends_the_loop
cd backend && uv run pytest -k "human_imitation" --cov    # coverage must stay at 85%+
cd frontend && npm test -- src/lib/chatEvents.test.ts -t "run_started"

cd backend && uv run python -m scripts.replay_build <project id> [<commit>]   # replay a generated app's build
```

`check.sh` runs: ruff check, ruff format --check, mypy, vulture, pytest --cov (backend); Biome on `frontend/` and on the app template, tsc, knip, Vitest (frontend). The frontend tools run through npm scripts (`npm run check|typecheck|unused|check:template|fix`), never bare `npx`. Run `npm install` in `frontend/` first.

## Architecture

```
router ──new_app──▶ planner ──▶ architect ──▶ coder ──▶ reviewer ──ok──▶ responder
   ├──edit──────────────────────▲                        errors ▼  ▲
   └──question───────────────────────────────────▶ responder   fixer (≤ MAX_FIX_ROUNDS)
```

- **One run** = one chat message. `api/chat.py` keeps a `ProjectRun` per project (the WebSocket hub): it gives the run an id, calls `agents/graph.run_build`, records the events for clients that reconnect, and saves the reply with its timeline (`Message.events`). Each agent `emit`s events (`agent_start`, `file_start`, `file_stream`, `file_written`, `build`, `status`, …). They are broadcast to the browser and logged by `api/run_log.py`.
- **Run settings travel in the LangGraph config**, not in globals: `configurable` holds `emit`, `runtime` (model per agent and server URLs from the Settings page), `models` (fake models injected by tests) and `human_imitation`. Read them with the helpers in `agents/common.py`.
- **Human imitation** (a per-project setting, read once when a run starts) changes only two things. The Coder and Fixer stream either through `LiveStreamer` (live typing) or through `SilentStreamer`. Commits are either one per file or one per build and per fix round. Everything else is identical in both modes.
- **No tool calling**: agents answer in plain-text formats (`<file path>`, `<edit>` SEARCH/REPLACE, `<dependency/>`, JSON). `llm/parsing/` reads them leniently, because small local models are the main target.
- **Before the Fixer**: the Reviewer runs `runtime/imports` autofix (deterministic fixes for TS1361, TS2304/2552, TS2613/2614, TS2307) and re-checks. `agents/fix_judging.py` undoes a fix round that made the build worse.
- **Generated apps** live in `backend/workspace/<project id>/`, copied from `backend/templates/react-vite/` (a template change affects every new app). Every path goes through `Workspace.resolve`. `package.json`/`package-lock.json` can only change through npm. Each project has its own git repo (`runtime/history.py`), its own Vite dev server (`runtime/preview.py`, ports 5200–5299, stopped when idle), and `tsc` + `vite build` checks (`runtime/builder.py`).
- **Configuration**: `backend/.env` (`config.Settings`) gives the defaults. Values saved from the Settings page are stored in the DB (`SettingKV`) and take precedence. SQLite by default (`backend/forge.db`), Postgres through `DATABASE_URL`.
- **Debugging**: every log line in `backend/logs/forge.log` carries `[<project id> <run id>]`, and the UI timeline shows the run id. `LOG_LLM_IO=true` writes full prompts and replies to `logs/llm_io.log`. See README "Debugging Forge".

## Conventions

- A broad `except Exception` needs `# noqa: BLE001` and a comment saying why it must be broad. Biome rules are switched off only per line, with `// biome-ignore lint/...: <reason>`.
- No ESLint: typescript-eslint doesn't support TypeScript 7, so the frontend uses Biome.
- Code style for Forge itself follows the rules it gives the agents (`backend/app/agents/prompts/style.md`): specific names, short functions, comments only for the why, no banner comments, no dead code.
- vulture can't see names used only as strings or by frameworks. Put each such name in `backend/vulture_whitelist.py`, with where it is used.

## Workflow in this repo

- Planning and history follow AI-DLC in `aidlc-docs/`. `aidlc-state.md` says where the work stands and what is next. `audit.md` gets an entry for every step (the user's request, what was done, the review). `construction/plans/*-tasks.md` hold the task checklists.
- The user works task by task on a feature branch:
  - Implement one task and update the docs (tick the task, `aidlc-state.md`, `audit.md`).
  - Run `scripts/check.sh`.
  - Run the code-review subagent (`/code-review`), fix its findings, and log the review in `audit.md`.
  - Make one commit per task.
  - Report, and wait for "next" before starting the following task.
- Don't push without the user's go-ahead.
- `backend/.env`, `forge.db`, `logs/`, `workspace/` and `.coverage` are git-ignored. Never commit them.
