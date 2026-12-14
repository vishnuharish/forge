# Dependencies

## Internal (backend)
```
api/chat ──► agents/graph ──► agents/* ──► agents/common ──► llm/providers
   │                              │                    └──► llm/parsing
   │                              ├──► runtime/workspace, builder, history, preview
   │                              └──► project_context (via state)
   ├──► project_context ──► db, models
   └──► db ──► config, models
api/projects ──► runtime/*, project_context, db, models
api/settings ──► db, llm/providers
main ──► api/*, db, logging_setup, runtime/preview
```

## Internal (frontend)
`pages/*` → `components/*` → `lib/api`, `lib/store`, `lib/useChat`, `lib/useTypewriter`.

## Frontend ↔ Backend
REST (`lib/api.ts`) and WebSocket (`lib/useChat.ts`); the `AgentEvent` union in `api.ts` must match events emitted by `backend/app/agents/*` and `api/chat.py`.

## External
| Dependency | Type | Required |
|---|---|---|
| At least one model server (Ollama / OpenAI-compatible / Anthropic) | Runtime | Yes |
| Node + npm/npx | Runtime (build checks, previews) | Yes |
| git | Runtime (history) | Optional (history disabled if missing) |
| Postgres | Runtime | Optional (SQLite default) |
| npm registry | Network for template/agent deps | Yes on first build per project |
