# Requirements: US-6.1 (human imitation toggle) and US-7.1 (maintainable codebase)

- **Branch**: `feature/us-6.1-7.1`
- **Stories**: `inception/user-stories/stories.md` (Epics E6, E7)
- **US-6.1 answers**: `human-imitation-questions.md`

## US-6.1: Human imitation toggle
| ID | Requirement | Status |
|---|---|---|
| FR-8.1 | A per-project setting `human_imitation` (default on), stored in its own table (`ProjectPreferences`, like `ProjectSpec`, so existing databases need no migration) and readable/writable via `GET/PUT /api/projects/{id}/preferences`. It is deleted with the project. | ✅ |
| FR-8.2 | A run reads the setting when it starts and keeps that mode until it ends; changes apply from the next run. The run's mode is sent in `run_started` and in `run_state` (for clients that reconnect). | ✅ |
| FR-8.3 | Off: Coder and Fixer send no live typing: no `file_stream`, and `file_start` only as a timeline row (`live: false`, no `base`), which the editor ignores. `file_written` and all other timeline events are unchanged. Automatic import fixes behave the same in both modes. | ✅ |
| FR-8.4 | Off: the coder's per-file commits become one "Build: <request>" / "Edit: <request>" commit, and the Fixer's become one "Fix build errors (round N)" per round. Commits that are already single are unchanged in both modes: "Remove files that are no longer used", "Fix imports", reverts and hand edits. | ✅ |
| FR-8.5 | Off keeps the `style.md` prompt rules, SEARCH/REPLACE diffs, build check and fix loop | ✅ |
| FR-8.6 | The project page has a "Human imitation" toggle replacing "Watch agents code". On: live typing, and the Code tab follows the agents. Off: neither; the tab and the selected file stay as they are, the file tree updates and the open file reloads. During a build, the UI follows that build's mode (FR-8.2), not the saved toggle. | ✅ |

## US-7.1: Maintainable codebase
| ID | Requirement | Status |
|---|---|---|
| NFR-12 | No behaviour change: every refactoring task keeps all tests passing; the moving of code is kept separate from changes to it | ⬜ |
| NFR-13 | Python: `ruff` lint and format, and a type checker (`mypy`) on `backend/app`, configured in `pyproject.toml` and passing | ✅ |
| NFR-14 | Frontend: a linter (TypeScript and React hooks rules) and formatter, configured and passing; strict `tsc` as today. Biome, not ESLint + Prettier: typescript-eslint does not support TypeScript 7 (user's choice, R4) | ✅ |
| NFR-15 | One command runs every check: lint, format check, types, backend and frontend tests | ✅ |
| NFR-16 | One responsibility per module: split `runtime/imports.py`, `agents/reviewer.py` and other long modules/functions; clear names; no unused code | ⬜ |
| NFR-17 | Debuggable: a run id in every log line of a run and in the UI timeline; no broad `except` that hides a cause without a comment; "Debugging Forge" section in the README | ⬜ |
| NFR-18 | Frontend tests (Vitest) for the code with logic: workspace store, typewriter, chat event handling | ✅ |
| NFR-19 | Reverse-engineering docs updated to the new layout | ⬜ |
| NFR-20 | Every module gets a readability pass, not only the largest: comments explain why, not what (`prompts/style.md`); no unused functions, exports or files (checked by vulture and knip) | ⬜ |
| NFR-21 | Backend tests cover the API, the chat WebSocket, the model providers and the preview manager before they are refactored; coverage measured by the check command (85%+ overall) | ✅ |
