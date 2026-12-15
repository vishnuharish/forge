# Code Quality Assessment

## Test Coverage
- **Backend**: Good for core logic. 61 test cases (53 functions) cover parsing, diff application, sandboxing, dependency ordering, live typing, git history, error parsing and the whole graph with fake LLMs.
- **Frontend**: None.
- **Integration with real models / npm**: Not automated.

## Code Quality Indicators
- **Linting / formatting**: ruff (lint + format) and mypy for the backend; Biome (lint + format) for the frontend (since US-7.1 R1–R4).
- **Unused code**: vulture for the backend, knip for the frontend (unused files, exports and dependencies), both in `scripts/check.sh` (since US-7.1 R15).
- **Code style**: Consistent; small modules, docstrings that explain *why*; shared style rules for generated code in `prompts/style.md`.
- **Documentation**: Good README (setup, architecture, limitations).

## Strengths
- Built for small local models: plain-text formats and lenient parsing, error code frames, syntax-first error ordering, automatic undo of harmful fix rounds.
- Path sandboxing and protected files (`package.json`, lockfile, `src/main.tsx`); npm package names validated by regex.
- Re-attachable runs: page reload re-joins a running build.
- Useful logging with per-project tags and optional full LLM I/O logs.

## Technical Debt / Risks
| Item | Impact |
|---|---|
| Generated apps run unsandboxed with the user's permissions | Security (documented) |
| No auth; CORS hard-coded to `localhost:5173` | Local-only by design |
| Run hub and preview manager are in-memory | Single backend process only; state lost on restart |
| Schema via `create_all`, no migrations | Column changes need manual handling (hence `ProjectSpec` as its own table) |
| No rollback UI (git only) | UX gap |
| Generated apps are browser-only | No real backend/auth/shared data (backend generation planned) |
| No frontend tests, no lint config | Regressions in UI/event handling go unnoticed |
