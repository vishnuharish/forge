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

## Unit / Graph Tests
```bash
cd backend && uv run pytest
```
Expected: 61 tests pass (53 test functions, some parametrized; verified 2026-12-14). They use fake LLMs and temporary SQLite/workspaces; no model server needed. `test_builder.py` parses tool output and does not require npm.

## Manual Integration Test
1. Start backend and frontend; open **Models** and click *Test* for each agent's model.
2. On Home, enter e.g. "A to-do app with categories and dark mode".
3. Verify: timeline runs through all agents, build passes (or fixer rounds are shown), preview loads on a port in 5200–5299.
4. Send an edit ("make the header purple"); verify diffs are applied and **Code → History** shows new commits.
5. Ask a question; verify no files change.
6. Reload the page during a run; verify the timeline re-attaches.
7. Click *Stop* during a run; verify the reply ends with "_Stopped._".

## Logs
- `backend/logs/forge.log` (rotated 5 MB × 5)
- `backend/logs/llm_io.log` when `LOG_LLM_IO=true`
