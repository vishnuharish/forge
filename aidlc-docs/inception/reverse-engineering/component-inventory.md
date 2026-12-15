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
| `test_edits.py` | 13 | SEARCH/REPLACE application, fallback |
| `test_graph.py` | 10 | Whole graph with fake LLMs: routing, fix loop, diff fallback |
| `test_workspace.py` | 10 | Path sandboxing, protected files |
| `test_parsing.py` | 12 | File/JSON parsing tolerance |
| `test_project_context.py` | 5 | Spec storage and rendering |
| `test_preferences.py` | 11 | Preferences API, races with delete, delete cleanup |
| `test_run_mode.py` | 6 | Run mode read at start, sent in events |
| `test_builder.py` | 4 | tsc/vite error parsing |
| `test_providers.py` | 11 | Model specs, provider settings, model lists with servers up and down |
| `test_run_log.py` | 4 | Run log lines: agent timings, build errors, quiet streaming events |
| `test_architect.py` | 7 | Reading the Architect's plan: lists, dropped files, empty edits, rejects |
| `test_api_settings.py` | 7 | Settings API: defaults, saving, bad specs, model list and test |
| `test_api_projects.py` | 12 | Project API: create, list, open, files, hand edits, history, spec, preview, delete |
| `test_chat_ws.py` | 7 | Chat WebSocket: run, empty message, busy, stop, failure, reconnect |
| `test_preview.py` | 10 | Preview manager with fake npm/Vite: start, reuse, stop, crash, install failure, packages, idle stop |
| `test_app_setup.py` | 4 | Logging (project id per line, LLM I/O log, polling filter), app startup |
| `frontend/src/lib/chatEvents.test.ts` | 14 | Chat state and workspace changes per server event |
| `frontend/src/lib/store.test.ts` | 5 | Workspace store: live file, versions |
| `frontend/src/lib/useTypewriter.test.ts` | 6 | `typeStep` typing animation |

## Totals
- Backend source files: ~30 Python modules, 8 prompts
- Frontend source files: 14 TS/TSX
- Tests: 213 backend test cases, 93% line coverage (61 at baseline, +51 in `import-contracts`, +101 in US-6.1 and US-7.1 so far) and 30 frontend (Vitest, since US-7.1 R5)
