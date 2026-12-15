# Forge: a multi-agent AI app builder

Describe an app in chat and a team of AI agents plans it, writes a React app, type-checks it, fixes its own errors and shows it in a live preview. You can watch the code being typed, or turn that off per project. Follow-up messages edit the app with small diffs, and every change is committed to git.

- **Backend:** Python, FastAPI, LangGraph
- **Frontend:** React, Vite, Tailwind, Monaco
- **Models:** local models through **Ollama** or any **OpenAI-compatible** server (LM Studio, vLLM, llama.cpp), or **Anthropic Claude**. You can pick a different model for each agent.

## How it works

```
router ──new app──▶ planner ──▶ architect ──▶ coder ──▶ reviewer ──ok──▶ responder
   │                               ▲                      │  ▲
   ├──edit─────────────────────────┘               errors ▼  │
   └──question────────────────────────────────▶ responder  fixer   (max 3 rounds)
```

| Agent | Job |
|---|---|
| Router | Sorts each message: new app, edit or question |
| Planner | Writes a product spec (features, screens, data, style) |
| Architect | Plans the files and their dependency order (JSON) |
| Coder | Writes the files. Independent files are written in parallel. Existing files get **SEARCH/REPLACE diffs** |
| Reviewer | Runs `tsc --noEmit` and `vite build`, then parses the errors |
| Fixer | Repairs the build errors with small diffs, then sends the project back to the Reviewer |
| Responder | Writes the chat reply or answers questions |

### "Human" coding
Each project has a **Human imitation** toggle in the page header (on by default). A build keeps the mode it started with; changing the toggle during a build applies from the next one.

| | On | Off |
|---|---|---|
| Live typing | Model output streams to the editor. In a diff, the caret moves to each changed spot, deletes the old text and types the new text. The Code tab follows the agents, and the preview comes back when the build ends. | No typing. Files appear when they are written; the tab and the open file stay as they are, and the open file reloads. The chat timeline still shows which file is being written. |
| Commits (**Code → History**) | One per file, such as `Add TodoList component` or `Fix TodoList: argument of type…` | One per build (`Build: <request>` / `Edit: <request>`) and one per fix round (`Fix build errors (round N)`) |

The same in both modes:
- **Incremental edits:** the coder changes only the lines it needs to, as SEARCH/REPLACE diffs. If a diff doesn't apply cleanly, the coder falls back to rewriting the whole file.
- **Readable code:** shared style rules (`backend/app/agents/prompts/style.md`) in the Coder and Fixer prompts.
- The build check, automatic import fixes and the fix loop, and the single commits for `Remove files that are no longer used`, `Fix imports`, reverted fix rounds and hand edits.
- The code editor is read-only while a build runs, so a hand edit can't overwrite what the agents write.

Small local models handle tool calling poorly, so the agents use plain-text formats (`<file>`, `<edit>`, JSON). The parser accepts common formatting mistakes such as code fences, missing closing tags and trailing commas.

## Setup

You need Python 3.11+ with [uv](https://docs.astral.sh/uv/), Node 20+ and git.

### 1. Choose your models

**Local (Ollama):**
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5-coder:14b      # or :7b on smaller GPUs; :32b if you can
```

**Claude:** put `ANTHROPIC_API_KEY=...` in `backend/.env`.

### 2. Backend
```bash
cd backend
cp .env.example .env               # set DEFAULT_MODEL, keys, server URLs
uv sync
uv run uvicorn app.main:app --reload --reload-dir app --port 8000
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173
```

Open http://localhost:5173, check **Models** (top right) and describe an app.

### Database: SQLite or Postgres
Forge stores projects, chat history and settings in SQLite (`backend/forge.db`) by default. To use Postgres instead, create a role and a database once:
```bash
sudo -u postgres psql -c "CREATE ROLE forge WITH LOGIN PASSWORD 'your-password';"
sudo -u postgres psql -c "CREATE DATABASE forge OWNER forge;"
```
Then set this in `backend/.env` and restart the backend. The tables are created on startup.
```
DATABASE_URL=postgresql+psycopg://forge:your-password@localhost:5432/forge
```
Data isn't copied between the two: switching starts with an empty database. Tests always use a temporary SQLite file.

### Choosing models
Model specs look like `provider:model`, for example `ollama:qwen2.5-coder:14b`, `openai_compatible:qwen2.5-coder-14b-instruct` or `anthropic:claude-sonnet-5-5`. You can set them in `.env` (`DEFAULT_MODEL`, `CODER_MODEL`, …) or in the Settings page, which takes precedence.

A good mixed setup is a small local model for **router** and **responder**, and your strongest model for **coder** and **fixer**. Coders run one at a time on local models and up to 4 at a time on Claude.

## Project layout
```
backend/app/agents/     LangGraph nodes, the graph, prompts/, live typing (live.py)
backend/app/llm/        provider layer + lenient output parsing (files, diffs, JSON)
backend/app/runtime/    workspace sandbox, Vite preview manager, build checker, git history
backend/app/api/        REST + chat WebSocket, run logging
backend/templates/      React + Vite + Tailwind starter for generated apps
backend/tests/          pytest; pipeline/ and imports/ hold the graph and import-fix tests
frontend/src/           pages/, components/ (code/, timeline/, project/, settings/), lib/ (hooks, API, store)
scripts/check.sh        every lint, type, unused-code and test check
backend/scripts/        replay_build.py: replay a generated app's build (see Debugging Forge)
```
Generated projects live in `backend/workspace/<id>/`, and each one is a normal Vite app with its own git repo.

## Tests
```bash
cd backend && uv run pytest          # add --cov for line coverage (must stay at 85%+)
cd frontend && npm test     # Vitest: chat event handling, workspace store, typing animation
```
The tests cover output parsing, applying diffs, workspace path sandboxing, dependency ordering, live-typing events, git history, project preferences, the API and chat WebSocket, the model providers, the preview manager, and the whole graph in both human imitation modes, using fake LLMs for routing, the fix loop and diff fallback (`tests/pipeline/fakes.py`).

## Code checks
```bash
scripts/check.sh          # every check: lint, formatting, types, unused code and tests, backend and frontend
scripts/check.sh --fix    # first rewrite formatting and apply safe lint fixes
```
It runs every check even when one fails, lists the ones that failed, and exits non-zero if any did. One at a time: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run vulture`, `uv run pytest` in `backend/`; `npm run check` (Biome), `npm run check:template` (Biome on the starter template in `backend/templates/react-vite`, configured in `backend/templates/biome.json` so the config is not copied into generated apps), `npm run typecheck`, `npm run unused` (knip), `npm test` in `frontend/` (after `npm install`). Unused code: vulture cannot see names used only as strings or by frameworks; each one it reports wrongly goes in `backend/vulture_whitelist.py` with where it is used. A rule is switched off for one line only with a comment that gives the reason (`# noqa: BLE001 - …`, `// biome-ignore lint/…: …`).

## Debugging Forge
Every run gets a short **run id**, shown in grey at the top of its timeline in the chat (for example `run 9f3a01c2`). Every log line of that run carries it, after the project id:
```
2026-12-15 10:02:11,482 INFO    [6ff6a2e7a41e 9f3a01c2] forge.agents: router: finished in 0.0s - new app
```
So one command gives a run's whole story, including the agents running in parallel:
```bash
grep 9f3a01c2 backend/logs/forge.log
```
What `backend/logs/forge.log` holds (it rolls over at 5 MB and keeps 5 old files):
- **The run**: its request, the models per agent, the human imitation mode, and at the end `run finished: ok|error|cancelled in Ns`.
- **Each agent**: when it started and `finished in Ns` with what it did; the Architect's planned files.
- **Each model call**: `request (N messages, N prompt chars)`, then `done in Ns (first token Ns, N chars out, tokens in/out, N tok/s)`, or `FAILED after Ns` with the error. A warning appears when a prompt may not fit Ollama's context window (`OLLAMA_NUM_CTX`), or when a model replied with nothing.
- **Builds**: `build: OK`, or each error with its file and line; automatic import fixes; fix rounds that were undone.
- **Failures**: a run that fails logs its traceback (`run failed`), and the chat shows the error.

More detail, in `backend/.env`:
- `LOG_LLM_IO=true` writes every full prompt and reply to `backend/logs/llm_io.log`, for when an agent did something odd and you need to see what it was told. Each entry's first line has the same project and run id.
- `LOG_LEVEL=DEBUG` adds a line for every other event of a run.

Elsewhere:
- **A generated app's history**: the Code tab's History panel, or `git log --stat` in `backend/workspace/<project id>/`. With human imitation on there is one commit per file, which shows which agent wrote what.
- **The preview**: when the dev server fails to start, the Preview tab shows its last output lines.
- **What the agents know about a project**: the Spec tab (the stored spec and change requests).

**Replaying a build.** To see why a run needed fix rounds, or to try a change to the automatic import fixes on a real app, replay one of the app's commits:
```bash
cd backend && uv run python -m scripts.replay_build <project id> [<commit>]
```
It exports the commit to a scratch folder (the project is not touched), runs the real type check and build, then the automatic import fixes the Reviewer would make, and prints the errors and fixes of each step. On MyBank's first build: 11 errors, 6 fixed automatically in 1.3 s, 4 left for the Fixer.

## Limitations (MVP)
- Generated apps run on your machine with your user's permissions, with no container sandbox. Only build apps you trust.
- No auth or multi-user support. Preview servers use ports 5200–5299 and stop after 15 idle minutes.
- There is history, but no one-click rollback yet. You can use `git` in the project folder.
