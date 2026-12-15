# Construction Tasks: US-6.1 and US-7.1

Branch `feature/us-6.1-7.1`.

For each task:
1. Implement it, with tests where there is logic.
2. Run the checks (`uv run pytest`; `npm run build` for the frontend; plus the lint and type checks once they exist).
3. Run the **code-review** subagent on the uncommitted diff, fix what it finds, and re-run the checks.
4. Make **one commit** for the task, tick it here, and add an `audit.md` entry.

If the code-review subagent cannot be started, stop and ask the user to start it.

## T0 Planning
- [x] **T0** Stories, US-6.1 answers, requirements, workflow plan, this task list (docs only)

## US-6.1 Human imitation toggle
- [x] **H1 Setting storage and API (U4)**: `ProjectPreferences` table; `GET/PUT /api/projects/{id}/preferences`; removed when the project is deleted. API tests with FastAPI's `TestClient`. (FR-8.1)
- [x] **H2 Run mode plumbing (U4 + U1)**: `chat._execute` reads the setting at run start and passes it to `run_build`; the run's config carries it, with a helper `human_imitation(config)` in `agents/common.py`; the run logs its mode and sends it in `run_started` and `run_state`. Tests: the flag reaches the nodes; the events carry the mode. (FR-8.2)
- [x] **H3 Live typing off (U1)**: Coder and Fixer use a silent streamer when off. Graph tests: on → `file_start`/`file_stream`; off → no `file_stream`, `file_start` with `live: false` (timeline row only), the same `file_written` events. (FR-8.3, FR-8.5)
- [x] **H4 Grouped commits off (U1 + U3)**: per-file commits only when on; when off, one coder commit ("Build: …" / "Edit: …") and one per fix round; "Remove files…", "Fix imports" and reverts unchanged. Graph tests on a git-initialised workspace check the commit messages in both modes, including an edit that deletes a file. (FR-8.4)
- [x] **H5 Project page toggle (U5)**: API client calls; a "Human imitation" toggle replaces "Watch agents code"; `followAgents` is removed from the store. During a build, follow-the-agents uses the run's mode from `run_started` / `run_state`; otherwise it uses the saved toggle. Check: `npm run build`, plus a manual check. Off: the tab and selected file stay put, and the open file reloads when rewritten. Flipping the toggle mid-build changes nothing until the next run. (FR-8.6)
- [x] **H6 Close US-6.1**: README "Human coding" section, build-and-test instructions, requirement statuses.

## US-7.1 Maintainable codebase
Tooling first, so each later refactor is checked by it.
- [x] **R1 Python lint**: `ruff` (dev dependency + config in `pyproject.toml`), fix the lint findings. (NFR-13)
- [x] **R2 Python format**: `ruff format` across `backend/`; a mechanical commit only. (NFR-13)
- [x] **R3 Python types**: `mypy` config for `backend/app`; fix the type errors. (NFR-13)
- [x] **R4 Frontend lint and format**: Biome (lint with React hooks rules, format, import order; replaces the planned ESLint + Prettier, which cannot run on TypeScript 7); `npm run lint`, `npm run format`, `npm run check`; fix the findings. (NFR-14)
- [ ] **R5 Frontend tests setup and tests**: Vitest; pull the chat event handling out of `useChat` into a pure function; tests for it, the workspace store and the typewriter. (NFR-18)
- [ ] **R6 One check command**: `scripts/check.sh`, running every check; documented in the README. (NFR-15)
- [ ] **R7 Split `runtime/imports.py`**: a package with exports, import statements, autofix rules and missing-module notes; same public API. (NFR-16)
- [ ] **R8 Split `agents/reviewer.py`**: reviewer (build check + autofix), fixer, and fix judging (verdicts, undo). (NFR-16)
- [ ] **R9 Agents cleanup**: shorten long functions in `coder.py` and `architect.py` (e.g. prompt building pulled out of `write_one`); clear names. (NFR-16)
- [ ] **R10 API cleanup**: move run event logging out of `api/chat.py`; tidy `api/projects.py`. (NFR-16)
- [ ] **R11 LLM layer cleanup**: `llm/parsing.py` split by format (files, edits, JSON) if that reads better; remove the `_add_imports` alias. (NFR-16)
- [ ] **R12 Error handling**: review every broad `except` (6 today), and narrow it or comment why it is broad. (NFR-17)
- [ ] **R13 Run id**: one id per run, set in a context variable, in every log line and in the `run_started`/`done` events; shown in the timeline. (NFR-17)
- [ ] **R14 Frontend components**: split `CodeView.tsx` (file tree, editor, live editor, history) and `AgentTimeline.tsx` into smaller components. (NFR-16)
- [ ] **R15 Unused code**: `vulture` (backend) and `knip` (frontend) added to the checks; remove the unused functions, exports and files they find. (NFR-16)
- [ ] **R16 Backend readability pass**: the modules no earlier task covers (`agents/common.py`, `live.py`, `graph.py`, router, planner, responder; `runtime/preview.py`, `builder.py`, `workspace.py`, `history.py`; `llm/providers.py`; `project_context.py`, `preferences.py`, `db.py`, `config.py`, `logging_setup.py`): short functions, clear names, comments that say why (`prompts/style.md` rules). (NFR-16, NFR-20)
- [ ] **R17 Frontend readability pass**: `Project.tsx` (pull the human imitation toggle and the tab-following logic into hooks), `Settings.tsx`, `Home.tsx`, `ChatPanel`, `PreviewFrame`, `api.ts`; same rules. (NFR-16, NFR-20)
- [ ] **R18 Test helpers**: shared fakes and helpers in `backend/tests` (fake models, `run`, commit-log helpers) in one place with clear names; no test behaviour change. (NFR-16)
- [ ] **R19 Close US-7.1**: README "Debugging Forge"; a manual end-to-end check (new app, edit, question, preview, history, both human imitation modes); update the reverse-engineering docs, unit map, requirement statuses and state. (NFR-17, NFR-19)
