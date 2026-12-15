# Build and Test Instructions

## Prerequisites
- Python 3.11+ with `uv`, Node 20+ with npm, git
- A model server: Ollama (e.g. `ollama pull qwen2.5-coder:7b`), an OpenAI-compatible server, or `ANTHROPIC_API_KEY` in `backend/.env`

## Backend
```bash
cd backend
cp .env.example .env          # set DEFAULT_MODEL, keys, server URLs, OLLAMA_NUM_CTX
uv sync
uv run uvicorn app.main:app --reload --reload-dir app --port 8000
```

## Frontend
```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
npm run build                 # type-check + production build
```

## All checks
```bash
scripts/check.sh
```
Expected: "All checks passed." and exit code 0 (verified 2026-12-15, US-7.1 R6).

## Unit / Graph Tests
```bash
cd backend && uv run pytest
```
Expected: 209 tests pass (verified 2026-12-15, US-7.1 R13). `scripts/check.sh` adds `--cov`: line coverage of `app/` is reported and must stay at 85% or more (92% at R6b). They use fake LLMs and temporary SQLite/workspaces; no model server needed. `test_builder.py` parses tool output and does not require npm.

```bash
cd frontend && npm test
```
Expected: 30 tests pass (verified 2026-12-15, US-7.1 R14): `chatEvents.test.ts` (how each server event changes the chat and the workspace), `timeline/steps.test.ts` (steps and the run id), `code/fileTree.test.ts`, `code/languages.test.ts`, `store.test.ts`, `useTypewriter.test.ts` (`typeStep`). No browser or backend needed.

## Manual Integration Test
1. Start backend and frontend; open **Models** and click *Test* for each agent's model.
2. On Home, enter e.g. "A to-do app with categories and dark mode".
3. Verify: timeline runs through all agents, build passes (or fixer rounds are shown), preview loads on a port in 5200–5299.
4. Send an edit ("make the header purple"); verify diffs are applied and **Code → History** shows new commits.
5. Ask a question; verify no files change.
6. Reload the page during a run; verify the timeline re-attaches.
7. Click *Stop* during a run; verify the reply ends with "_Stopped._".

## Checking human imitation (US-6.1)
1. On a project, keep **Human imitation** on and ask for a small change: the Code tab opens and the code is typed live; **Code → History** has one commit per file.
2. Turn it off and ask for another change: the tab and the open file stay; the file list updates and the open file reloads; the timeline still lists the files; History has one `Edit: <request>` commit (plus `Fix build errors (round N)` per fix round).
3. Flip the toggle during a build: the build keeps its mode; the next build uses the new one. `backend/logs/forge.log` shows `human imitation: on|off` for each run.
4. Reload the page during a build: the page follows that build's mode (sent in `run_state`).

## Logs
- `backend/logs/forge.log` (rotated 5 MB × 5)
- `backend/logs/llm_io.log` when `LOG_LLM_IO=true`

## Checking the automatic import fixes (cycle `import-contracts`)
1. Build an app on a local model, e.g. the MyBank prompt (accounts, transactions, loans, `src/types.ts`).
2. In the timeline, a failed build is followed by a Reviewer line "Fixed N import problem(s) automatically: …", and **Code → History** shows a "Fix imports" commit.
3. In `backend/logs/forge.log`, look for `auto-fix:` lines. Fewer `fixer: started` lines than before means the model fixer got fewer rounds.
4. If a file imports a module nobody wrote, the fixer's prompt (in `logs/llm_io.log` with `LOG_LLM_IO=true`) contains "Missing modules … Create `src/….ts` exporting: …".

Replay reference (2026-12-15): MyBank's real first build (project `6ff6a2e7a41e`, commit `76ca1e5`) with real `tsc`: 11 errors → one automatic pass (6 fixes, 1.3 s including builds) → 4 errors. Those were 3× TS2307 `@/utils`, now with a create-file note for the fixer, and 1 real type error (TS2322) left for the fixer.
