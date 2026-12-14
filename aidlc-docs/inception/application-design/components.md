# Application Design: Components

## Component Responsibilities and Interfaces

### Agent nodes (`backend/app/agents/`)
All nodes: `async def <name>_node(state: BuildState, config: RunnableConfig) -> dict` (partial state update), emitting `agent_start` / `agent_end`.

| Node | Reads | Writes | Notes |
|---|---|---|---|
| router | `user_message`, `history`, workspace | `intent`, resets run fields | No LLM call on fresh template |
| planner | `user_message`, `history` | `spec` | temp 0.4 |
| architect | `spec` or `project_context`, workspace | `file_plan`, `deletes`, `dependencies` | Pydantic-validated JSON plan; `order_files` for waves; ensures `src/App.tsx` on new apps |
| coder | `file_plan`, `spec`/`project_context`, workspace | `written_files`, `dependencies` | Semaphore 1 (local) / 4 (Claude); diffs on edits; commits per file |
| reviewer | `build_errors`, `fix_round`, `fix_backup` | `build_errors`, `fix_attempts` | `check_project`; `judge_fix`; `_undo` |
| fixer | `build_errors`, `fix_attempts` | `fix_round`, `fix_backup`, files | Syntax errors first; warmer retry when stuck; full file when small (≤200 lines) |
| responder | whole state | `reply` | streams `token` events |

Routing functions: `route_intent(state)`, `should_fix(state)`.

### Shared services
| Service | Interface |
|---|---|
| `common.run_llm(llm, msgs, emit, who, meta=None, on_text=None)` | Streams a model call, logs, strips thinking |
| `common.agent_model(config, agent, **kw)` | Resolves `model.<agent>` from runtime settings |
| `providers.get_chat_model(spec, runtime, temperature, max_tokens)` | Builds LangChain chat model |
| `parsing.parse_files / parse_edits / apply_edits / extract_json` | Lenient LLM output handling |
| `Workspace(project_id)` | `read/write/remove/list_files/source_files/snapshot/resolve` |
| `builder.check_project(ws)` | `list[BuildError]` |
| `preview_manager` | `start/stop/get/ensure_installed/add_dependencies` |
| `history` | `init_repo/commit/log_entries/file_commit_message` |
| `project_context` | `load/render/record_run/delete` |

### API layer
REST routers in `api/projects.py`, `api/settings.py`; WebSocket hub in `api/chat.py` (`ProjectRun`: subscribers, task, events, partial_reply). See `../reverse-engineering/api-documentation.md`.

### Frontend
| Component | Depends on |
|---|---|
| `useChat` | WebSocket, `api.getProject`, `useWorkspace` |
| `CodeView` | `api.listFiles/readFile/writeFile/history`, `useWorkspace.liveFile`, `useTypewriter` |
| `PreviewFrame` | `api.previewStatus/previewStart`, `previewVersion` |
| `SpecView` | `api.getSpec` |
| `Settings` page | `api.getSettings/saveSettings/listModels/testModel` |

## Component Dependency Rules
- Agents never touch the DB directly; persistence happens in `api/chat.py` and `project_context.py`.
- All file I/O goes through `Workspace` (sandboxing).
- All npm work for a project goes through `preview_manager` (per-project lock).
- Event shapes are a contract between `agents/*`, `api/chat.py` and `frontend/src/lib/api.ts`.
