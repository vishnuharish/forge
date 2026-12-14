# System Architecture

## System Overview
Two local processes plus child processes per project:

```
Browser (React UI, :5173)
   │  REST /api/*  +  WebSocket /ws/projects/{id}/chat   (Vite dev proxy)
   ▼
FastAPI backend (:8000)
   ├── LangGraph agent pipeline ──► LLM providers (Ollama / OpenAI-compatible / Anthropic)
   ├── SQLite or Postgres (projects, messages, settings, specs)
   └── per project: workspace/<id>/  (files + git)
          ├── npx tsc / vite build   (Reviewer checks)
          └── npx vite dev server    (preview, ports 5200–5299)  ◄── iframe in browser
```

## Agent Pipeline (LangGraph)
```
router ──new_app──▶ planner ──▶ architect ──▶ coder ──▶ reviewer ──ok──▶ responder ──▶ END
   │                               ▲                       │  ▲
   ├──edit─────────────────────────┘                errors ▼  │
   └──question──────────────────────────────▶ responder   fixer  (≤ MAX_FIX_ROUNDS)
```
- State: `BuildState` TypedDict (`backend/app/agents/state.py`).
- Config `configurable`: `emit` (event callback), `runtime` (settings from DB), `models` (test overrides). Recursion limit 40.
- Router skips the LLM when the workspace still holds the template (`project_is_fresh`).
- Reviewer judges each fix round (`fixed/better/changed/same/worse`) and **undoes** a round that made things worse.

## Data Flow: one chat run
1. Client sends `{"type":"message"}` over the WebSocket.
2. `chat._execute` stores the user message, loads runtime settings and project context, calls `run_build`.
3. Agents emit events (`agent_start`, `token`, `file_start`, `file_stream`, `file_written`, `build`, …) broadcast to every subscriber of the project; non-streaming events are kept in `ProjectRun.events`.
4. A reconnecting client receives `run_state` and re-attaches to a running build.
5. At the end, the assistant message with its event timeline is stored, the spec/changes are recorded, and `done` is broadcast.

## Integration Points
| External | How |
|---|---|
| Ollama | `langchain_ollama.ChatOllama`, `/api/tags` for model list |
| OpenAI-compatible server | `langchain_openai.ChatOpenAI`, `/models` |
| Anthropic | `langchain_anthropic.ChatAnthropic`, needs `ANTHROPIC_API_KEY` |
| npm / npx | install deps, `tsc --noEmit`, `vite build`, `vite` dev server |
| git | per-project repo, one commit per file written |

## Infrastructure
Local only. No containers, no auth, single backend process (in-memory run hub and preview manager).
