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
| Reviewer / Fixer | `agents/reviewer.py` | Build check, fix loop, undo |
| Responder | `agents/responder.py` | Chat replies |
| Live streamer | `agents/live.py` | Live-typing events |
| Prompts | `agents/prompts/` | router, planner, architect, coder, coder_edit, fixer, responder, style |
| Providers | `llm/providers.py` | Model construction/listing |
| Parsing | `llm/parsing.py` | Lenient output parsing, diff application |
| Workspace | `runtime/workspace.py` | Sandboxed FS |
| Builder | `runtime/builder.py` | tsc / vite build checks |
| Preview manager | `runtime/preview.py` | Dev servers |
| History | `runtime/history.py` | Git |
| Imports | `runtime/imports.py` | Exports manifest, automatic import fixes |
| Project context | `project_context.py` | Spec memory |
| Preferences | `preferences.py` | Per-project human imitation setting |
| API | `api/projects.py`, `api/chat.py`, `api/settings.py` | HTTP/WS |
| Persistence | `db.py`, `models.py` | SQLModel |

## Frontend Components
Pages: `Home`, `Project`, `Settings`. Components: `ChatPanel`, `AgentTimeline`, `CodeView`, `PreviewFrame`, `SpecView`, `Logo`. Lib: `api`, `useChat`, `chatEvents`, `store`, `useTypewriter`.

## Test Components
| File | Test functions | Covers |
|---|---|---|
| `test_edits.py` | 13 | SEARCH/REPLACE application, fallback |
| `test_graph.py` | 10 | Whole graph with fake LLMs: routing, fix loop, diff fallback |
| `test_workspace.py` | 10 | Path sandboxing, protected files |
| `test_parsing.py` | 9 | File/JSON parsing tolerance |
| `test_project_context.py` | 5 | Spec storage and rendering |
| `test_preferences.py` | 11 | Preferences API, races with delete, delete cleanup |
| `test_run_mode.py` | 6 | Run mode read at start, sent in events |
| `test_builder.py` | 4 | tsc/vite error parsing |
| `test_providers.py` | 2 | Model spec parsing |
| `frontend/src/lib/chatEvents.test.ts` | 14 | Chat state and workspace changes per server event |
| `frontend/src/lib/store.test.ts` | 5 | Workspace store: live file, versions |
| `frontend/src/lib/useTypewriter.test.ts` | 6 | `typeStep` typing animation |

## Totals
- Backend source files: ~30 Python modules, 8 prompts
- Frontend source files: 14 TS/TSX
- Tests: 141 backend test cases (61 at baseline, +51 in `import-contracts`, +29 in US-6.1 and US-7.1 so far) and 25 frontend (Vitest, since US-7.1 R5)
