# API Documentation

Base: backend on `:8000`; the frontend dev server proxies `/api` and `/ws`.

## REST
| Method | Path | Body / Query | Returns |
|---|---|---|---|
| GET | `/api/health` | | `{ok: true}` |
| GET | `/api/projects` | | `Project[]` |
| POST | `/api/projects` | `{prompt, name?}` | `Project` (workspace created from template, git init) |
| GET | `/api/projects/{id}` | | `{project, messages}` |
| DELETE | `/api/projects/{id}` | | stops preview, deletes workspace, messages, spec |
| GET | `/api/projects/{id}/files` | | `{files: string[]}` |
| GET | `/api/projects/{id}/file` | `?path=` | `{path, content}` |
| PUT | `/api/projects/{id}/file` | `{path, content}` | manual edit (sandboxed, protected files refused) |
| GET | `/api/projects/{id}/history` | | `{commits: Commit[]}` |
| GET | `/api/projects/{id}/spec` | | `{spec, changes, updated_at}` |
| GET | `/api/projects/{id}/preferences` | | `{human_imitation}` (default `true`) |
| PUT | `/api/projects/{id}/preferences` | `{human_imitation: bool}` | `{human_imitation}`; applies from the next run |
| GET | `/api/projects/{id}/preview` | | `PreviewStatus` |
| POST | `/api/projects/{id}/preview/start` | | `PreviewStatus` |
| POST | `/api/projects/{id}/preview/stop` | | `PreviewStatus` |
| GET | `/api/settings` | | `{agents, values}` |
| PUT | `/api/settings` | `{values}` | updated settings (unknown keys ignored) |
| GET | `/api/models` | | `{ollama[], openai_compatible[], anthropic[], errors{}}` |
| POST | `/api/models/test` | `{model}` | `{ok, reply? , error?}` |

Runtime setting keys: `model.<agent>` for `router, planner, architect, coder, fixer, responder`, `ollama_base_url`, `openai_compatible_base_url`.

## WebSocket `/ws/projects/{id}/chat`
Closes with `4404` if the project does not exist.

**Client → server**
- `{"type":"message","content":"..."}`: start a run (refused with an `error` event if one is running)
- `{"type":"stop"}`: cancel the running build

**Server → client** (`AgentEvent`, `frontend/src/lib/api.ts`)
| type | Fields |
|---|---|
| `run_started` | `human_imitation` (the run's mode, kept until it ends) |
| `run_state` | `running, events, partial_reply, human_imitation` (sent on connect during a run) |
| `agent_start` / `agent_end` | `agent, label` / `agent, detail, files?, content?` |
| `progress` | `agent, chars, path?` |
| `token` | `agent, text` (responder reply stream) |
| `file_start` / `file_stream` / `file_written` | live typing: `path, base?, live?` (`live: false` = human imitation off, timeline row only, no `file_stream`) / `content` / `lines, content?` |
| `file_deleted` | `path` |
| `build` | `status: ok/errors, errors?` |
| `status`, `warning`, `error` | `message` |
| `done` | `status: ok/error/cancelled, message` (stored assistant message) |

## Data Models
- **Project**: `id` (12-hex), `name`, `description`, `created_at`, `updated_at`
- **Message**: `id`, `project_id`, `role` (user/assistant), `content`, `events` (JSON), `created_at`
- **SettingKV**: `key`, `value`
- **ProjectSpec**: `project_id`, `spec`, `changes` (`[{request, files, at}]`), `updated_at`

## Agent Output Formats (LLM ↔ backend)
- Files: `<file path="src/...">…</file>`
- Edits: `<edit path="…">` with SEARCH/REPLACE blocks
- Dependencies: `<dependency name="pkg"/>`; deletions: `<delete path="…"/>`
- Router / Architect: JSON (`{"intent": …}`, `{"files":[{path,purpose,depends_on}], "delete":[…]}`)
