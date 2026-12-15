# Code Structure

## Build System
- **Backend**: Python ≥3.11, `uv` (`backend/pyproject.toml`, `uv.lock`), pytest with `asyncio_mode=auto`.
- **Frontend**: npm + Vite; `npm run build` = `tsc --noEmit && vite build`.
- **Generated apps**: template `backend/templates/react-vite/` (React 19, Tailwind 4, react-router, lucide-react).

## Key Modules
### Backend (`backend/app/`)
| File | Responsibility |
|---|---|
| `main.py` | FastAPI app, CORS for :5173, lifespan (init DB, stop previews) |
| `config.py` | `Settings` from `.env`; `AGENTS` tuple; per-agent model defaults |
| `db.py` | Engine (SQLite/Postgres), `create_all`, runtime settings load/save |
| `models.py` | `Project`, `Message`, `SettingKV`, `ProjectSpec`, `ProjectPreferences` |
| `project_context.py` | Spec + change history fed to agents on edits (with backfill) |
| `preferences.py` | Per-project preferences (`human_imitation`), read once when a run starts |
| `logging_setup.py` | Console + rotating `logs/forge.log`, optional `llm_io.log`, project and run id on every line |
| `agents/graph.py` | Graph wiring, `run_build` |
| `agents/router.py` | Intent classification (`new_app`/`edit`/`question`) |
| `agents/planner.py` | Product spec (Markdown) |
| `agents/architect.py` | JSON file plan (validated `src/` paths, `.ts/.tsx/.css`), dependency ordering |
| `agents/coder.py` | Writes files in parallel waves (1 at a time locally, 4 on Claude), diffs for edits, whole-file fallback, npm deps |
| `agents/reviewer.py` | Reviewer: build check, automatic import fixes, judging the last fix round |
| `agents/fixer.py` | Fixer: prompt with errors and related files, apply edits, commit |
| `agents/fix_judging.py` | Whether a fix round helped (`judge_fix`), its outcome text, undoing a round |
| `agents/responder.py` | Chat reply / answers |
| `agents/live.py` | `LiveStreamer` (partial file bodies for live typing) and `SilentStreamer` (file announcements only, human imitation off) |
| `agents/common.py` | Model lookup, emit, `run_llm` streaming, prompt loading |
| `agents/prompts/*.md` | System prompts per agent + shared `style.md` |
| `llm/providers.py` | `ModelSpec`, `get_chat_model`, model listing/testing |
| `llm/parsing/` | Package; `from app.llm.parsing import …` gives its public API |
| `llm/parsing/cleanup.py` | Thinking blocks, code fences, paths |
| `llm/parsing/files.py` | `<file>`, `<dependency>`, `<delete>` blocks |
| `llm/parsing/edits.py` | `<edit>` SEARCH/REPLACE blocks and applying them |
| `llm/parsing/streaming.py` | The block being written now (live typing) |
| `llm/parsing/json_output.py` | JSON in a reply |
| `runtime/workspace.py` | Path-sandboxed file I/O, protected files, prompt snapshots |
| `runtime/builder.py` | `tsc` + `vite build`, error parsing, error formatting with code frames |
| `runtime/preview.py` | Per-project Vite dev server, port allocation, idle reaper |
| `runtime/history.py` | Git init/commit/log, human-style commit messages |
| `runtime/imports/` | Package; `from app.runtime.imports import …` gives its public API |
| `runtime/imports/exports.py` | What a file exports, where an import points, the exports manifest for prompts |
| `runtime/imports/statements.py` | Parsing and rewriting import statements |
| `runtime/imports/rules.py` | One fix per kind of build error (TS1361, TS2304/TS2552, TS2613/TS2614) |
| `runtime/imports/missing_modules.py` | Imports of project files that do not exist (TS2307): repoint, or a note for the Fixer |
| `runtime/imports/autofix.py` | Applies the rules to a build's errors |
| `api/projects.py` | Projects, files, history, spec, preview REST |
| `api/chat.py` | WebSocket run hub (`ProjectRun`), run id, saving the request and reply |
| `api/run_log.py` | `RunLog`: one log line per agent step, build result and warning of a run |
| `api/settings.py` | Settings and models REST |
| `../scripts/replay_build.py` | Replays a generated app's build and the automatic import fixes on a scratch copy of one commit |

### Frontend (`frontend/src/`)
| File | Responsibility |
|---|---|
| `main.tsx` | Routes `/`, `/projects/:id`, `/settings` |
| `pages/Home.tsx` | Prompt box, project list |
| `pages/Project.tsx` | Resizable chat / preview-code-spec layout; its state comes from the `lib/use*` hooks |
| `pages/Settings.tsx` | Per-agent models, server URLs, test model |
| `components/ChatPanel.tsx`, `AgentTimeline.tsx` | Messages and agent event timeline (shell and run id) |
| `components/timeline/` | `steps.ts` (events → one step per agent, run id), `StepRow.tsx` (a step: files, build errors, notes) |
| `components/CodeView.tsx` | Code tab layout: tree and history left, editor or live editor right |
| `components/code/` | `FileTree`, `FileEditor` (+ `useOpenFile`: load, dirty, save with the on-disk check), `LiveEditor` (typing), `HistoryPanel`, `fileTree.ts`, `languages.ts` |
| `components/PreviewFrame.tsx` | Preview iframe, desktop/mobile; a placeholder while it starts or after it failed |
| `components/project/` | `HumanImitationToggle`, `TabButton` and `IconButton` for the project page header |
| `components/settings/AgentModelCard.tsx` | One agent's provider, model and test button on the Settings page |
| `components/SpecView.tsx` | Stored spec and change list |
| `lib/api.ts` | Typed REST client + `AgentEvent` union |
| `lib/useChat.ts` | WebSocket connection and reconnect; hands each event to `chatEvents` |
| `lib/chatEvents.ts` | Pure functions: how each server event changes the chat state and the workspace store |
| `lib/store.ts` | Zustand workspace store (live file, file and preview versions, selected file) |
| `lib/useHumanImitation.ts` | The project's saved toggle: load, save, only the latest save counts |
| `lib/useFollowAgents.ts` | The project page's tab: follow the typing to the code tab, back to the preview after the run |
| `lib/useInitialPrompt.ts`, `lib/usePreview.ts` | The first prompt from Home (read once); preview status polling |
| `lib/useTypewriter.ts` | Typing animation toward target content |

## Checks and tests
- `scripts/check.sh`: ruff (lint, format), mypy, vulture, pytest with coverage (85%+), Biome on the frontend and on the app template, tsc, knip, Vitest.
- `backend/tests/`: `pipeline/` (whole graph with fake models, `fakes.py`), `imports/` (one file per `runtime/imports` module, `samples.py`), one file per other module; `support.py` for helpers shared across folders.
- `frontend/src/**/*.test.ts`: next to the code they test.

## Design Patterns
- **State machine / pipeline**: LangGraph `StateGraph` with conditional edges.
- **Observer**: `emit` callback → `ProjectRun.broadcast` to all WebSocket subscribers.
- **Strategy**: provider chosen by `provider:` prefix of the model spec.
- **Lenient parser**: plain-text tags instead of tool calling, for small local models.
- **Backup/undo**: Fixer records file contents; Reviewer restores them if the round made it worse.
- **Per-project locks**: asyncio locks around npm and git operations.
