# Component Inventory

## Application Packages
| Component | Path | Type |
|---|---|---|
| Forge backend | `backend/app/` | Python service (FastAPI) |
| Forge frontend | `frontend/` | React SPA |
| Generated-app template | `backend/templates/react-vite/` | Starter project copied per project |

## Backend Components
| Component | Path | Purpose |
|---|---|---|
| Agent pipeline | `agents/graph.py`, `state.py` | LangGraph orchestration |
| Router | `agents/router.py` | Intent classification |
| Planner | `agents/planner.py` | Product spec |
| Architect | `agents/architect.py` | File plan and ordering |
| Coder | `agents/coder.py` | File writing, diffs, deps |
| Reviewer / Fixer | `agents/reviewer.py`, `agents/fixer.py`, `agents/fix_judging.py` | Build check, fix loop, undo |
| Responder | `agents/responder.py` | Chat replies |
| Live streamer | `agents/live.py` | Live-typing events |
| Prompts | `agents/prompts/` | router, planner, architect, coder, coder_edit, fixer, responder, style |
| Providers | `llm/providers.py` | Model construction/listing |
| Parsing | `llm/parsing/` (package) | Lenient output parsing, diff application |
| Workspace | `runtime/workspace.py` | Sandboxed FS |
| Builder | `runtime/builder.py` | tsc / vite build checks |
| Preview manager | `runtime/preview.py` | Dev servers |
| History | `runtime/history.py` | Git |
| Imports | `runtime/imports/` (package) | Exports manifest, automatic import fixes, missing-module notes |
| Project context | `project_context.py` | Spec memory |
| Preferences | `preferences.py` | Per-project human imitation setting |
| API | `api/projects.py`, `api/chat.py`, `api/settings.py` | HTTP/WS |
| Persistence | `db.py`, `models.py` | SQLModel |

## Frontend Components
Pages: `Home`, `Project`, `Settings`. Components: `ChatPanel`, `AgentTimeline` (with `timeline/`: `steps`, `StepRow`), `CodeView` (with `code/`: `FileTree`, `FileEditor`, `LiveEditor`, `HistoryPanel`, `useOpenFile`, `fileTree`, `languages`), `PreviewFrame`, `SpecView`, `Logo`. Lib: `api`, `useChat`, `chatEvents`, `store`, `useTypewriter`.

## Test Components
| File | Test functions | Covers |
|---|---|---|
| `test_edits.py` | 11 | SEARCH/REPLACE application, live typing events, refused ambiguous edits |
| `pipeline/test_pipeline_flow.py` | 7 | Whole graph with fake LLMs: which agents run per intent, what the Coder sees, live typing per mode |
| `pipeline/test_fix_loop.py` | 8 | Reviewer and Fixer: automatic import fixes, fix rounds, undoing a worse fix |
| `pipeline/test_coder_runs.py` | 3 | Coder in a run: exports list, diff fallback, a failed file stops its level |
| `pipeline/test_pipeline_commits.py` | 4 | Commits per human imitation mode, deletes, commits after a failure |
| `imports/test_exports.py` | 10 | Exports of a module, import path resolution, the exports list |
| `imports/test_import_statements.py` | 1 | Parsing and rendering import statements |
| `imports/test_autofix_type_imports.py` | 5 | Autofix TS1361 |
| `imports/test_autofix_missing_names.py` | 6 | Autofix TS2304/TS2552 |
| `imports/test_autofix_import_kind.py` | 4 | Autofix TS2614/TS2613 |
| `imports/test_missing_modules.py` | 4 | TS2307: path rewrite or a note for the Fixer |
| `test_history.py` | 4 | Commit messages and contents, cancelled git commands |
| `test_workspace.py` | 5 | Path sandboxing, protected files |
| `test_parsing.py` | 12 | File/JSON parsing tolerance |
| `test_project_context.py` | 5 | Spec storage and rendering |
| `test_preferences.py` | 11 | Preferences API, races with delete, delete cleanup |
| `test_run_mode.py` | 7 | Run mode and run id read at start, sent in events |
| `test_builder.py` | 6 | tsc/vite error parsing, the Fixer's error report, fix judging |
| `test_providers.py` | 10 | Model specs, provider settings, model lists with servers up, down or misconfigured |
| `test_run_log.py` | 4 | Run log lines: agent timings, build errors, quiet streaming events |
| `test_architect.py` | 8 | Reading the Architect's plan; file ordering by dependencies |
| `test_api_projects.py` | 12 | Project, file, history, spec and preview endpoints |
| `test_api_settings.py` | 7 | Settings and model endpoints |
| `test_chat_ws.py` | 7 | Chat WebSocket: runs, stop, busy, reconnect |
| `test_preview.py` | 11 | Preview manager with a fake dev server; port checks |
| `test_app_setup.py` | 4 | Logging setup and app startup |

## Totals
- Backend source files: ~30 Python modules, 8 prompts
- Frontend source files: 14 TS/TSX
- Tests: 214 backend test cases, 93% line coverage (61 at baseline, +51 in `import-contracts`, +102 in US-6.1 and US-7.1 so far) and 30 frontend (Vitest, since US-7.1 R5)
