# Units of Work

The system decomposes into five units. All are implemented in the MVP baseline; future changes should name the unit(s) they touch.

| Unit | Scope | Code | Tests |
|---|---|---|---|
| **U1 Agent Pipeline** | Graph, all agent nodes, prompts, live typing, project context use | `backend/app/agents/`, `backend/app/project_context.py` | `tests/pipeline/`, `test_project_context.py` |
| **U2 LLM Provider & Parsing** | Model specs, providers, listing/testing, lenient parsing, diff application | `backend/app/llm/` | `test_providers.py`, `test_parsing.py`, `test_edits.py` |
| **U3 Project Runtime** | Workspace sandbox, build checks, preview servers, git history, template | `backend/app/runtime/`, `backend/templates/react-vite/` | `test_workspace.py`, `test_builder.py`, `test_history.py`, `test_preview.py`, `tests/imports/` |
| **U4 API & Persistence** | REST, WebSocket run hub, DB models, settings, config, logging | `backend/app/api/`, `db.py`, `models.py`, `config.py`, `logging_setup.py`, `main.py` | `test_api_projects.py`, `test_api_settings.py`, `test_chat_ws.py`, `test_run_mode.py`, `test_run_log.py`, `test_preferences.py`, `test_app_setup.py` |
| **U5 Web UI** | Pages, components, API client, chat hook, store | `frontend/src/` | none |

## Unit Dependencies
```
U5 Web UI ──(REST/WS contract)──► U4 API & Persistence ──► U1 Agent Pipeline ──► U2 LLM
                                          │                        │
                                          └────────► U3 Project Runtime ◄──┘
```

## Story → Unit Map
| Story | Units |
|---|---|
| US-1.1 | U4, U5, U3 |
| US-1.2, US-1.3 | U1, U2, U3 |
| US-2.1 | U1, U2 |
| US-2.2 | U1, U4 |
| US-2.3, US-2.4 | U1, U4, U5 |
| US-3.1 | U1, U5 |
| US-3.2 | U3, U5 |
| US-3.3 | U4, U5 |
| US-3.4, US-3.5, US-3.6 | U3, U4, U5 |
| US-3.7 ⬜ | U3, U4, U5 |
| US-4.x | U2, U4, U5 |
| US-5.1 ⬜ | U1 (prompts, architect, reviewer), U3 (template, preview) depending on option |
| US-6.1 ⬜ | U1, U3, U4, U5 |
| US-7.1 ⬜ | all (U1–U5), split per unit |
