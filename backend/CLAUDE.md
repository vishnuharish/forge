# Backend (Python, FastAPI, LangGraph)

Run everything from this folder with `uv run …` (Python 3.11 target; ruff line length 100).

## Agents (`app/agents/`)

- Each node is `async def <name>_node(state: BuildState, config) -> dict`. It returns only the state keys it changes (`state.py`). It emits `agent_start` first and `agent_end` last, and those two events frame its step in the UI timeline.
- Get models with `agent_model(config, agent, temperature=…)` and stream them with `common.run_llm`. `run_llm` logs timing and tokens, emits progress or tokens, and drops `<think>` blocks. Never call a model directly: tests replace models through `configurable["models"]`.
- System prompts live in `prompts/<agent>.md` (loaded with `load_prompt`). `style.md` is shared by the Coder and the Fixer. The router, architect, coder, coder_edit, fixer and responder prompts are filled with `str.format`, so a literal brace in them must be doubled (`{{`).
- Coder: files are written level by level, in the Architect's dependency order (`order_files`). A level runs 1 file at a time on local models and 4 at a time on Claude (`write_level` cancels the rest of a level when one file fails). Existing files get `<edit>` diffs; when a diff doesn't apply, the Coder rewrites the whole file.
- Fixer: it sees only the files with errors, plus related ones. Writes to any other file are skipped. It may never edit `src/main.tsx` or the package files. A round that makes the build worse is undone by `fix_judging.undo_round`. The loop stops at `MAX_FIX_ROUNDS` (default 3).
- Commits in a run are shielded from cancellation (`asyncio.shield`), and leftovers are committed in a `finally`. Pressing Stop must never leave a written file uncommitted or `.git/index.lock` behind (`runtime/history._git` waits for git).

## Runtime (`app/runtime/`)

- `Workspace` is the only way to touch a project's files. Its errors are `WorkspaceError`, which is a `ValueError`.
- `imports/` is a package: import its public API from `app.runtime.imports`, and add any new fix rule to `autofix.RULES`, keyed by TS error code. A rule changes code only when there is exactly one safe answer. Otherwise it leaves a note for the Fixer.
- npm and git operations take a per-project `asyncio.Lock`.

## API (`app/api/`)

- When you add an event type, update every place that handles it: the frontend `AgentEvent` union (`frontend/src/lib/api.ts`), `frontend/src/lib/chatEvents.ts`, and, if it should appear in the log or the timeline, `api/run_log.py` and `frontend/src/components/timeline/steps.ts`.
- Events with `type` `token` and `file_stream` are not stored in `ProjectRun.events`. `file_start`/`file_written` are stored without their file contents.

## Tests (`tests/`)

- `conftest.py` gives every test its own workspace folder and SQLite file, with no API key.
- The user's `backend/.env` changes the defaults (model, `LOG_LLM_IO`), so tests compare against `get_settings()`, never against literal defaults.
- `tests/pipeline/` runs the whole graph with scripted fake models: `fakes.models(router=[...], coder=[...])`, `fakes.run(ws, message, fakes)`. Use `CapturingChat` to assert on a prompt. The `fake_runtime` fixture replaces npm and the build check; append lists of `BuildError` to script the result of each build.
- `tests/imports/` has one file per `runtime/imports` module. The MyBank snippets in `samples.py` come from a real failed run.
- There are no `__init__.py` files. Import helpers absolutely, for example `from tests.pipeline.fakes import run` (`pythonpath = ["."]`), and keep test file names unique across folders.
- Tests marked `needs_git` (`tests/support.py`) are skipped when git is missing. Nothing runs npm or a real model.
