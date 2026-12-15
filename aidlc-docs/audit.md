# AI-DLC Audit Log

## Workspace Detection
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "Create AIDLC files for this project"
**AI Response**: Detected brownfield repo (`backend/` FastAPI + LangGraph, `frontend/` React + Vite, one commit `e4f7275`). No existing `aidlc-docs/`. Proceeding with reverse engineering.
**Context**: INCEPTION - Workspace Detection

---

## Reverse Engineering
**Timestamp**: 2026-12-14T00:00:00Z
**AI Response**: Read README, config, models, DB, agent graph and all agent nodes, LLM providers/parsing, runtime (workspace, preview, builder, history), REST + WebSocket APIs, frontend API client/store/hooks/pages, and the generated-app template. Produced 8 reverse-engineering artifacts.
**Context**: INCEPTION - Reverse Engineering

---

## Requirements, Stories, Design, Units
**Timestamp**: 2026-12-14T00:00:00Z
**AI Response**: Documented as-built requirements (FR/NFR), personas and user stories, component design and five units of work. All marked as implemented in the MVP baseline. Backend generation recorded as a backlog item with no option chosen (per user discussion 2026-12-13).
**Context**: INCEPTION - Requirements Analysis / User Stories / Application Design / Units Generation

---

## Build and Test
**Timestamp**: 2026-12-14T00:00:00Z
**AI Response**: Documented build, run and test instructions from README and `pyproject.toml` (61 backend test cases across 7 files, all passing).
**Context**: CONSTRUCTION - Build and Test

---

## Cycle `import-contracts`: Requirements Analysis
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "is it good if we add the tools for this application, will it improve the coder and fixer agent or how can we fix the coder and fixer agent code mismatch?" Then: "follow the aidlc flow for this fix", and "Split this into tasks and fix increamentally".
**AI Response**: Analysed `backend/logs/forge.log` for MyBank (`6ff6a2e7a41e`): all 11 first-build errors were cross-file import/export mismatches; fixer rounds took 11–19 min each and made no progress. Recommended deterministic import fixes plus an exports manifest over model tool calling, because a tool loop on the local CPU model re-sends the prompt each turn. Asked Q1–Q4.
**Answers**: Q1 A (all three parts), Q2 A (backlog tool calling for Claude), Q3 A (fixer creates missing modules from a note), Q4 A (Standard depth).
**Context**: INCEPTION - Requirements Analysis

---

## Cycle `import-contracts`: Workflow Planning
**Timestamp**: 2026-12-14T00:00:00Z
**AI Response**: Planned 8 construction tasks (T1–T8) with a stop after each; skipped user stories, application design and units generation (reasons in the workflow plan). Waiting at gate A.
**Context**: INCEPTION - Workflow Planning

---

## Cycle `import-contracts`: T1 Prompt fixes
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next" (gate A approved)
**AI Response**: `backend/app/agents/prompts/coder.md`: added two rules: never import project files that are not planned or shown (define small helpers locally instead), and import every type you use. Narrowed the `import type` rule to types and interfaces, naming hooks, components and functions as normal imports. Added the same two rules, shortened, to `coder_edit.md`. Escaped the example's braces for `str.format`. Both prompts render; `uv run pytest`: 61 passed (the graph tests format the coder prompt).
**Context**: CONSTRUCTION - import-contracts T1 (FR-7.4)

---

## Cycle `import-contracts`: T2 Export analysis
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next"
**AI Response**: Added `backend/app/runtime/imports.py`:
- `module_exports(text) -> Exports(default, values, types)`: regex-based, ignores comments; handles declarations, `export { a as b, type C }`, re-exports, and default exports by name, by declaration or anonymous.
- `resolve_module(ws, from_file, spec)`: `@/`, relative paths, extensions, `index` files; returns None for packages and missing files.
- `exports_manifest(ws, paths, max_chars=1500)`: one line per file, capped.

Added `backend/tests/test_imports.py` (18 cases, using MyBank snippets). On the real MyBank workspace (12 files) the manifest is 669 chars, about 170 tokens (NFR-11). `uv run pytest`: 79 passed.
**Context**: CONSTRUCTION - import-contracts T2 (U3)

---

## Cycle `import-contracts`: T3 Manifest for the coder
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next"
**AI Response**: In `backend/app/agents/coder.py` `write_one`, each coder call now gets a section "Project files that exist now and their exports", built by `exports_manifest` when that file's turn comes (so with one-at-a-time local coding, every earlier file is listed). It also explains `default X` and `type X`, and leaves out the file being written. Added `test_coder_sees_exports_of_files_written_before` to `backend/tests/test_graph.py`. `uv run pytest`: 80 passed. FR-7.2 and FR-7.4 are now ✅.
**Context**: CONSTRUCTION - import-contracts T3 (U1, FR-7.2, NFR-11)

---

## Cycle `import-contracts`: T4 Autofix framework + TS1361
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next"
**AI Response**:
- `backend/app/runtime/imports.py`: added `parse_imports` / `ImportStmt.render` (import statements, including multi-line, `type` modifiers, default and namespace imports). Added `autofix(ws, errors) -> AutofixResult(backup, notes)` with a rule table keyed by TS code; it only edits `src/*.ts(x)` and never `src/main.tsx`. First rule `fix_type_only_value_import` (TS1361) moves the name into a value import (new, or joined to an existing one) and keeps the real types type-only.
- `backend/app/llm/parsing.py`: `_add_imports` is now public `add_imports` (alias kept).
- `backend/app/agents/reviewer.py`: `_autofix_imports` runs after `check_project`, at most `AUTOFIX_PASSES = 2` times. Each pass emits `file_written` + `status` events, logs `auto-fix: …`, commits "Fix imports" and re-checks. It runs before the round is judged and uses no fix round.

Deviation from the plan: `autofix` returns `AutofixResult` (backup + notes) instead of a bare dict, so the timeline can say what was fixed.

Tests: 9 new in `test_imports.py` (parse/render, TS1361 cases, untouched cases) and `test_reviewer_fixes_import_errors_without_the_fixer` in `test_graph.py`; that test fails with `AUTOFIX_PASSES = 0`. `uv run pytest`: 90 passed. End-to-end with the real `tsc` on a scratch copy, using MyBank's `useLocalStorage.ts` with `import type { useState, useEffect }`: TS1361 at lines 21 and 23 → autofix → build clean.
**Context**: CONSTRUCTION - import-contracts T4 (U3 + U1, FR-7.1, FR-7.1a, NFR-10)

---

## Cycle `import-contracts`: T5 Missing names (TS2304/TS2552)
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next"
**AI Response**: Added `fix_missing_name` to `backend/app/runtime/imports.py`, registered for TS2304 and TS2552.
- React hooks and APIs are imported from `react`; React types are added with `type`.
- Otherwise the rule imports from the single project file that exports the name (default, value or type). When the name is exported more than once, `src/types.ts` wins; if there is still more than one, or none, nothing changes. TypeScript's "Did you mean" suggestion is ignored.
- Already-imported names are skipped. The name joins an existing import of the same module (`./types` and `@/types` count as the same); otherwise a new line is added in the file's quote style via `add_imports`.

Helpers: `module_spec`, `_add_import`. Tests: 8 new in `test_imports.py`, using MyBank's first `DepositWithdrawForm` and `DashboardPage` headers. `uv run pytest`: 98 passed. End-to-end with the real `tsc` on a scratch copy of the original `DepositWithdrawForm.tsx` (MyBank commit `416cd4f`): 4 errors (TS2304 Account, TS2552 Transaction ×3) → one automatic pass → build clean.
**Context**: CONSTRUCTION - import-contracts T5 (U3, FR-7.1b)

---

## Cycle `import-contracts`: T6 Default/named imports (TS2614/TS2613)
**Timestamp**: 2026-12-14T00:00:00Z
**User Input**: "next"
**AI Response**: Added `fix_import_kind` to `backend/app/runtime/imports.py`. It finds the import statement at the error's line (multi-line imports included), resolves the module and checks its real exports:
- TS2614: `import { X }` → `import X` when the module's default export is X, or when tsc suggested exactly that and the statement has no default yet.
- TS2613: `import X` → `import { X }` when the module has no default export but exports X by name.
- Otherwise no change.

**Deviation**: planned as TS1192. Running real `tsc` showed it reports **TS2613** (with a suggestion) when a matching named export exists; TS1192 only appears when there is none, and then there is no safe fix. Requirement FR-7.1c updated.

Tests: 7 new in `test_imports.py` (MyBank `{ useLocalStorage }`, reverse case, multi-line import, 4 cases left alone). `uv run pytest`: 105 passed. End-to-end with the real `tsc` on a scratch project with both errors: one automatic pass → build clean.
**Context**: CONSTRUCTION - import-contracts T6 (U3, FR-7.1c)

---

## Cycle `import-contracts`: T7 Missing local modules (TS2307) + fixer context
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**:
- `backend/app/runtime/imports.py`: added `fix_missing_module` (TS2307, project paths only). It rewrites the import spec when exactly one existing file exports every name the import needs (values as values, default by name). It also added `missing_module_notes(ws, errors)`: for each missing project module, the file to create, the names it must export (default/value/type) and the files that import it.
- `backend/app/agents/reviewer.py` `fixer_node`: the prompt now includes the missing-module notes and the exports manifest of all source files.
- `backend/app/agents/prompts/fixer.md`: one paragraph on using the notes and the exports list.

Tests: 6 new in `test_imports.py`, including MyBank's three components importing `formatCurrency`/`formatDate` from the never-written `@/utils`. Added `test_fixer_is_told_which_module_to_create` to `test_graph.py`. Its first draft scripted a re-check that does not happen when autofix changes nothing, so it passed via a second fixer round; the script was corrected and the test now asserts exactly one round. `uv run pytest`: 112 passed. End-to-end with the real `tsc`: `@/utils` (exports in `src/lib/format.ts`) rewritten automatically; `@/helpers` (no provider) left, and the note says to create `src/helpers.ts` exporting `formatDate`.
**Context**: CONSTRUCTION - import-contracts T7 (U3 + U1, FR-7.1d, FR-7.3)

---

## Cycle `import-contracts`: T8 Build and Test, cycle closed
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `uv run pytest`: 112 passed. Replayed MyBank's real first build (commit `76ca1e5` of project `6ff6a2e7a41e`, exported read-only to a scratch folder) with the real `tsc` and the reviewer's automatic passes: 11 errors → 1 pass, 6 fixes (Account/Transaction/Loan imports, `useState`/`useEffect` value import, default `useLocalStorage`), 1.3 s → 4 errors. The 4 are 3× TS2307 `@/utils` (the fixer now gets "Create `src/utils.ts` exporting: formatCurrency, formatDate …") and 1 TS2322 type error that needs the model. The original run spent 3 fixer rounds (~45 min) and stayed at 11.
NFR-11: coder adds a ~60-token header + manifest (~170 tokens for MyBank); fixer adds notes + manifest ≈ 225 tokens (chars/4 estimate). NFR-10: rules change nothing when ambiguous (tests), and each pass is committed and shown in the timeline. Both ✅.
Updated build-and-test instructions, requirement statuses, state, code-structure, component inventory and unit test mapping. Not committed; waiting for the user.
**Context**: CONSTRUCTION - import-contracts T8 (Build and Test)

---

## User Stories: US-6.1 and US-7.1
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "Create Two stories 1. To toggle human imitation on the code generation / fix 2. refactor the entier application, This application code should be easily maintainable, easily readable, easily debuggable, The code should be how the human writes a code"
**AI Response**: Added Epic E6 / US-6.1 (human imitation toggle) and Epic E7 / US-7.1 (refactor Forge) to `inception/user-stories/stories.md`, with acceptance criteria and units. Checked the code first: "human imitation" covers live typing (`agents/live.py`, `useTypewriter`), per-file human-style commits and the `style.md` prompt rules; the existing "Watch agents code" checkbox only controls switching to the Code tab. Recorded 4 open questions for US-6.1. US-7.1 is planned to be split per unit. Both added to the backlog in `aidlc-state.md` and to the story → unit map.
**Context**: INCEPTION - User Stories

---

## US-6.1 clarification
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "lets clarify US-6.1"
**AI Response**: Asked the 4 open questions.
**Answers**: Q1 A (keep style.md rules when off), Q2 A (keep SEARCH/REPLACE diffs), Q3 A (per project, takes effect from the next run), Q4 A (merge "Watch agents code" into one "Human imitation" toggle). Recorded in `inception/requirements/human-imitation-questions.md`; US-6.1 acceptance criteria updated and the open questions replaced by decisions.
**Context**: INCEPTION - User Stories / Requirements Analysis

---

## Cycle `user-stories-6-7`: Workflow Planning and task split (T0)
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "Split the User stories into small tasks, create a new branch for the US stories, implement the tasks on the same branch, on completion of each task there should be 1 commit, before every commit the code-review sub agent should be called, If you can't call the subagent, ask me I will trigger the subagent"
**AI Response**: Created branch `feature/us-6.1-7.1` from `main`. Wrote `user-stories-6-7-requirements.md` (FR-8.1–8.6 for US-6.1, NFR-12–19 for US-7.1), `user-stories-6-7-workflow-plan.md` (US-6.1 first; tooling before refactors; moves separate from changes) and the task list `user-stories-6-7-tasks.md`: T0, H1–H6, R1–R15. Each task gets one commit, after the checks and a code-review subagent run on the uncommitted diff. T0 commits the planning docs.
**Context**: INCEPTION - Workflow Planning

---

## T0 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 5 issues in the planning docs, all fixed:
1. Per-file commits are only for the Coder and Fixer; "Fix imports", reverts and "Remove files…" are already single commits.
2. "Including automatic import fixes" contradicted "Fix imports stays as it is": import fixes are now stated as the same in both modes.
3. The coder's separate "Remove files that are no longer used" commit was not covered: it stays as is in both modes, and the H4 tests include a delete.
4. A mid-build toggle would put the UI and backend out of sync: the run's mode is now sent in `run_started` / `run_state`, and the UI follows it during a build (FR-8.2, FR-8.6, H2, H5).
5. Off-mode editor behaviour was unspecified: the tab and selected file stay; the tree updates and the open file reloads (`CodeView` already reloads on `fileVersion`).
**Context**: CONSTRUCTION - T0 review

---

## H1 Setting storage and API
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Added the `ProjectPreferences` table (`human_imitation`, default on), `app/preferences.py` (load with defaults, save, delete) and `GET/PUT /api/projects/{id}/preferences`; deleting a project deletes its preferences. New `tests/test_preferences.py` (8 tests, FastAPI `TestClient` on the projects router). Full suite: 120 passed.
**Context**: CONSTRUCTION - H1 (FR-8.1)

---

## H1 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 2 issues, both fixed:
1. Two quick toggles on a project with no saved row could both insert, and the second returned a 500. `save()` now retries as an update after a primary-key conflict.
2. A save racing a project delete could leave an orphan row (SQLite) or return a 500 (Postgres). The save now uses the request's session, a conflict becomes a 404, and the endpoint checks the project again after saving and removes the row if it is gone. Two tests cover these paths.
**Context**: CONSTRUCTION - H1 review

---

## H2 Run mode plumbing
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `chat._execute` reads the project's `human_imitation` once when a run starts, keeps it on `ProjectRun`, logs "human imitation: on/off", sends it in `run_started` and in `run_state` (new `ProjectRun.state_event()`), and passes it to `run_build`, which puts it in the run config. Agents read it with `common.human_imitation(config)` (default on). Nothing changes behaviour yet; H3 and H4 use it. New `tests/test_run_mode.py` (8 tests), including a toggle flipped mid-run that only affects the next run. Full suite: 129 passed.
**Context**: CONSTRUCTION - H2 (FR-8.2)

---

## H2 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 3 issues, all fixed:
1. A database error while reading the setting would kill the run with no reply and no `done` event. `_read_mode` now logs the error and falls back to on.
2. A client reconnecting between `create_task` and the task starting got the previous run's mode and events. The new `start_run` resets the run and reads the mode before creating the task.
3. (From H1) On Postgres, a preferences save landing mid-delete made `DELETE /api/projects/{id}` fail on the foreign key. The delete now rolls back, removes the new row and retries once.
Tests were added for each.
**Context**: CONSTRUCTION - H2 review

---

## H3 Live typing off
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Added `SilentStreamer` (same interface as `LiveStreamer`, sends nothing) and `make_streamer(ws, emit, agent, config)` in `agents/live.py`; the Coder and both Fixer calls use it, so with human imitation off there are no `file_stream` events and `file_start` is sent as a timeline row only (`live: false`, no `base`; `useChat` does not start live typing for it). `file_written`, prompts, diffs and the fix loop are unchanged. New graph test, run in both modes: live typing from the Coder and Fixer only when on, and the same `file_start` paths and `file_written` events either way. Full suite: 132 passed; `npm run build` OK.
**Context**: CONSTRUCTION - H3 (FR-8.3, FR-8.5)

---

## H3 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 2 issues, both fixed:
1. Dropping `file_start` in off mode would have removed the timeline's "writing <file>" rows, so a slow local model would show no progress. Off mode now sends `file_start` with `live: false` and no `base`; `useChat` skips live typing for it. FR-8.3 and the H3 task text were updated to match.
2. (From H1/H2) `delete_project` deleted the workspace before the database commit, so a failed delete left a project without its files, and the retry caught any `IntegrityError`. The files are now deleted after the commit, and the retry runs only when a preferences row reappeared. New test: a delete that fails keeps the files and the project.
**Context**: CONSTRUCTION - H3 review

---

## H4 Grouped commits off
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: With human imitation off, the Coder skips its per-file commits and makes one commit for the files it wrote ("Build: <request>" for a new app, "Edit: <request>" otherwise; new `history.request_commit_message`, first line of the request, at most 72 characters), and the Fixer makes one "Fix build errors (round N)" commit per round. With it on, nothing changes. "Remove files that are no longer used", "Fix imports", reverts and hand edits are the same in both modes. New graph tests on git-initialised workspaces: a new app with a fix round in each mode, and an edit that deletes a file in each mode, checking subjects and files per commit. Full suite: 139 passed.
**Context**: CONSTRUCTION - H4 (FR-8.4)

---

## H4 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 4 issues, all fixed:
1–2. With human imitation off, a Coder run that was stopped, or where one file's model call failed, left the files already written uncommitted (and other files of the same level could still be written after the error). Each level is now gathered with `return_exceptions=True` (the first error is re-raised after the level finishes), and the grouped commit runs in a `finally`, shielded from cancellation. New test: a failing second file still commits the first as "Build: …".
3. The same for the Fixer's "Fix build errors (round N)" commit: now in a `finally`, shielded.
4. (From H3) With the files removed after the database commit, an `OSError` from removing them gave a 500 for a project that was already deleted, and the files could never be cleaned up through the API. It is now logged and the delete succeeds. New test.
**Context**: CONSTRUCTION - H4 review

---

## H5 Project page toggle
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `api.getPreferences` / `api.savePreferences`; `run_started` and `run_state` types carry `human_imitation`. `useChat` keeps the run's mode as `runMode` (reset when a message is sent, set from `run_started` / `run_state`). On the project page a "Human imitation" checkbox replaces "Watch agents code"; it loads and saves the project setting and its tooltip says a change applies from the next build. Following the agents uses the run's mode, falling back to the saved setting before the server has announced it: on, the code tab opens while an agent types and the preview comes back when the run ends; off, the tab and selected file stay, and the open file reloads through `fileVersion`. The return to the preview now happens only when a run ends, not when the toggle is switched on while idle. `followAgents` / `setFollow` removed from the store. Check: `npm run build` (tsc + vite) OK; manual check in the browser by the user.
**Context**: CONSTRUCTION - H5 (FR-8.6)

---

## H5 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 2 issues, both fixed:
1. A late preferences load could overwrite a toggle, and a failed save reverted to `!on` even after later toggles. The toggle is now disabled until the setting has loaded; only the latest save's outcome may change it; a failed save re-reads the server's value instead of guessing.
2. The toggle kept the previous project's value (or the default) after switching projects, or when the load failed. The setting is now reset to "not loaded" for each project; responses and in-flight saves for a project that was left are ignored; a failed load disables the toggle with a tooltip saying so.
**Context**: CONSTRUCTION - H5 review

---

## H6 Close US-6.1
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: README "Human coding" section rewritten around the toggle (on/off table; what is the same in both modes). Build-and-test: 139 tests; new "Checking human imitation" manual steps. FR-8.1–8.6 ✅ in `user-stories-6-7-requirements.md` and added to `requirements.md`; US-6.1 ✅ in `stories.md`; reverse-engineering docs list the preferences API, the `human_imitation` field of `run_started` / `run_state`, `file_start.live`, `preferences.py` and the new test files. State: US-6.1 done; next R1. The manual browser check (H5) is for the user to do.
**Context**: CONSTRUCTION - H6 (US-6.1 complete)

---

## H6 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 1 issue (in the H5 code), fixed here: with human imitation on, the page went back to the preview as soon as the run ended, while the editor was still replaying the typing. That unmounted the live editor before it called `endLive`, leaving `liveFile` set: file-tree clicks were ignored and the next run's Code tab no longer followed the agents. The return to the preview now waits until the typing has finished, as before H5. `npm run build` OK.
**Context**: CONSTRUCTION - H6 review

---

## R1 Python lint
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "start the refactoring work, remember each task that has code changes has to be reviewed by the code review subagent and commited."
**AI Response**: Added `ruff` as a backend dev dependency, configured in `pyproject.toml` (rules E, W, F, I, B, BLE, UP, SIM, RUF; `fastapi.Depends` allowed in defaults; line length left to the formatter in R2). Fixed all 44 findings: import order, `datetime.UTC`, `TimeoutError`, ambiguous `l` names, one nested `if`, an unused import and variable in tests, a shared mutable list on the tests' `CapturingChat`, and the preview's log-reading task, which was not kept referenced and could be garbage-collected (now stored on `PreviewServer.log_reader`). Enabling BLE made the existing `# noqa: BLE001` comments meaningful; two unneeded ones were removed. `uv run ruff check` clean; 139 tests pass.
**Context**: CONSTRUCTION - R1 (US-7.1)

---
## R1 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R1 review

---

## R2 Python format
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Ran `uv run ruff format` over `backend/` (line length 100, double quotes): 31 files reformatted, no other change. `ruff check` clean; 139 tests pass.
**Context**: CONSTRUCTION - R2 (US-7.1)

---
## R2 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found nothing in the formatting, and 2 issues in the US-6.1 page code (H5/H6), fixed here:
1. If the user left the Code tab while the typing was still replaying after a run, the pending "return to preview" stayed set and later pulled them to Preview when they came back to Code. Choosing a tab by hand now cancels it.
2. The project page instance was reused across projects, so the previous project's run mode (and tab) carried over and the Code tab could follow or ignore the agents by the wrong setting. `ProjectPage` now renders the page keyed by project id, so each project starts with fresh state. `npm run build` OK.
**Context**: CONSTRUCTION - R2 review

---

## R3 Python types
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Added `mypy` (dev dependency; config in `pyproject.toml`: `files = ["app"]`, pydantic plugin, `check_untyped_defs`, `warn_unused_ignores`, `no_implicit_optional`). Fixed all 13 errors: SQLModel columns in `order_by` / `where` wrapped in `col()`; `record_run` takes a `Mapping` (the run's `BuildState`); the stop message only cancels an existing task; the preview's readiness check skips a server with no port; the `import type` autofix rule keeps the moved name in a typed list instead of an optional. `uv run mypy` clean; ruff clean; 139 tests pass.
**Context**: CONSTRUCTION - R3 (US-7.1)

---

## R3 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found nothing in the type fixes, and 2 issues in the US-6.1 code, fixed here:
1. With human imitation off the editor stayed editable during a build, so saving a file the agents had just rewritten (the reload is skipped for a dirty buffer) overwrote their work. The editor is now read-only, with Save disabled, while any build runs (README updated).
2. When one file of a level failed, the coder waited for every other file of that level (minutes each on a local model) before reporting it. `write_level` now cancels the rest on the first failure, waits until they have stopped, then raises it; the grouped commit still runs after. New test `test_a_failed_file_stops_the_rest_of_its_level` (140 tests). mypy, ruff and `npm run build` OK.
**Context**: CONSTRUCTION - R3 review

---

## R4 Frontend lint and format
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"; then, asked which tool to use because typescript-eslint does not support TypeScript 7: "Biome (Recommended)"
**AI Response**: Added Biome (`biome.json`: recommended rules plus the React domain, 2-space indent, 120 columns, double quotes; `npm run lint` / `format` / `check`). Fixed the findings: the file tree is built without non-null assertions or returning `forEach` callbacks; `main.tsx` fails clearly if `#root` is missing; a template literal and an optional chain. Effects that re-run on purpose when a value changes (file version, conversation length, new file to type) and the array-index keys of append-only lists keep their code, with a `biome-ignore` comment giving the reason; the two old `eslint-disable` comments became `biome-ignore`. Then `biome check --write` formatted 12 files and sorted imports. README gains "Code checks"; NFR-13 and NFR-14 ✅. `npm run check` and `npm run build` OK.
**Context**: CONSTRUCTION - R4 (US-7.1)

---
## R4 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found nothing in the Biome changes, and 2 issues in R3's `write_level` (stopping a level on the first failure), fixed here:
1. With human imitation on, a file cancelled between being written and its own commit stayed uncommitted (or staged, to be swept into an unrelated commit). Per-file commits are now shielded, and the coder's final commit takes every written file that has no commit yet, in both modes.
2. Cancelling a git command left the process running, holding `.git/index.lock` so the next commit failed. `_git` now kills and waits for it before re-raising. New test `test_a_cancelled_git_command_is_stopped` (141 tests). ruff, mypy OK.
**Context**: CONSTRUCTION - R4 review

---

## US-7.1 scope check
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "does this user story covers all the logic which was written should be like a hand written code ?" — then, on the proposal to add four tasks: "yes"
**AI Response**: The acceptance criteria covered it, but the tasks only reached the largest files. Added R15 unused code (vulture, knip), R16 backend readability pass over the modules no task covered, R17 frontend readability pass (incl. `Project.tsx`, `Settings.tsx`), R18 test helpers; closing task renumbered R19 and given a manual end-to-end check. New NFR-20 (every module gets a readability pass; no unused code).
**Context**: CONSTRUCTION - US-7.1 plan change

---

## R5 Frontend tests
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Added Vitest (`npm test`). The WebSocket event handling moved out of `useChat` into `lib/chatEvents.ts`: `chatAfterEvent` (chat state after an event), `messageSent`, `runFinished`, and `applyToWorkspace` (editor, file list and preview); `useChat` now only connects, reconnects and hands events over, and no longer re-renders on every store change. 25 tests: `chatEvents.test.ts` (14), `store.test.ts` (5), `useTypewriter.test.ts` (6, `typeStep`). README and build-and-test updated; NFR-18 ✅. Biome and `npm run build` OK.
**Context**: CONSTRUCTION - R5 (US-7.1)

---
## R5 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 4 issues (all in code from R3/R4 or the US-6.1 lock), fixed here:
1. A file with unsaved edits when a build started could still overwrite the agents' rewrite once the editor unlocked. Save now reads the file first; if it changed since it was opened, the user is asked before their version replaces it.
2. If reloading the chat after `done` failed, the run never ended (spinner, locked editor). The run now ends anyway, with an error asking to refresh.
3. With human imitation on, a stop during a fix round could leave a file the Fixer wrote without a commit. The Fixer now does what the coder does: shielded per-file commits, and a final commit for any file without one.
4. R4's kill of a cancelled git command could itself leave `.git/index.lock` behind (SIGKILL). `_git` now waits for git to finish before re-raising; the test checks it ran to the end. 141 backend and 25 frontend tests pass; ruff, mypy, Biome, build OK.
**Context**: CONSTRUCTION - R5 review

---

## US-7.1 backend test gap
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "what about the backend?", "are we doing this reactoring only for the the frontend ?", then "yes" to adding R6b
**AI Response**: Measured backend coverage: 81% overall; `api/settings.py` 0%, `main.py` 0%, `logging_setup.py` 40%, `runtime/preview.py` 41%, `llm/providers.py` 53%, `api/projects.py` 66%, `api/chat.py` 67%. Explained that US-7.1 covers both backend and frontend (R1–R3, R7–R13, R15–R16, R18 are backend). Added R6b (backend tests for the gaps, coverage in the check command) before R7; new NFR-21.
**Context**: CONSTRUCTION - US-7.1 plan change

---

## R6 One check command
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "yes" (add R6b, then start R6); during R6: "make sure all the code is this repository should follow hand written code"
**AI Response**: Added `scripts/check.sh` (and `--fix`): backend ruff lint, ruff format check, mypy, pytest; frontend Biome, tsc, Vitest. Every check runs even after a failure; failures are listed and the exit code is 1 (checked with a temporary lint error: exit 1; clean: exit 0). README "Code checks" and build-and-test updated; NFR-15 ✅. For the new instruction: checked every tracked file against the tasks; the starter template (`backend/templates/react-vite`), the test files and `scripts/check.sh` were not covered. R17 now includes the template (with a Biome check), R18 every test file, and the task plan gains a coverage list of all 72 code files with the task that reviews each; R19 confirms every one is ticked. US-7.1 gains an "Every file" acceptance criterion.
**Context**: CONSTRUCTION - R6 (US-7.1)

---
## R6 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 2 issues in `scripts/check.sh`, fixed here:
1. With `--fix`, a lint error ruff cannot fix stopped the formatting step (`&&`). The fix steps now run separately.
2. The frontend checks used `npx`, which without `node_modules` could download unrelated npm packages named `tsc` or `biome`. They now use npm scripts (`check`, new `typecheck`, `test`; new `fix` for `--fix`), which only run the project's own tools. `scripts/check.sh` exit 0; `--fix` exit 0.
**Context**: CONSTRUCTION - R6 review

---

## R6b Backend tests for the gaps
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: 49 new backend tests (141 → 190), coverage 81% → 92%: `test_api_settings.py` (7), `test_api_projects.py` (12, with a fake preview manager), `test_chat_ws.py` (7, a fake build over a real WebSocket: run, busy, stop, failure, reconnect), `test_preview.py` (10, fake npm and a tiny server in Vite's place), `test_app_setup.py` (4, logging and startup), and 9 more in `test_providers.py`. Found and fixed a test isolation bug: the database engine was cached for the whole session, so every test shared the first test's database; `conftest.py` now resets it per test. Tests that read defaults compare with the settings instead of hard-coded values (the developer's `backend/.env` changes them). `pytest-cov` added; `scripts/check.sh` runs pytest with `--cov` and fails below 85%. NFR-21 ✅.
**Context**: CONSTRUCTION - R6b (US-7.1)

---
## R6b code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 3 timing races in the new tests, one of which is also an app bug, all fixed:
1. When a dev server failed to start, `start()` built the error from the log before the log reader had read the server's last lines, so the user could see "dev server did not start:" with no reason. It now stops the server and waits (up to 2 s) for the reader to finish first.
2. The "VITE ready" log test used a fixed 0.1 s sleep; it now waits with a deadline (`eventually`).
3. The warm-up test checked a start that a new project only schedules; the fake now records the call when it is made. Preview and project API tests passed 3 runs in a row; `scripts/check.sh` passes (190 tests, 92%).
**Context**: CONSTRUCTION - R6b review

---

## R7 Split runtime/imports.py
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `runtime/imports.py` (633 lines) became the package `runtime/imports/`: `exports.py` (122), `statements.py` (78), `rules.py` (277), `missing_modules.py` (116), `autofix.py` (57), and `__init__.py` re-exporting the same public API, so no caller changed. Code moved only: an AST comparison of every top-level definition before and after shows none missing, added or changed, apart from two helpers now shared between modules losing their underscore (`_replace_spans` → `replace_spans`, `_first_quoted` → `quoted_name`). ruff, mypy, 190 tests pass. Reverse-engineering docs and the coverage list updated.
**Context**: CONSTRUCTION - R7 (US-7.1)

---
## R7 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no code issue; it warned that the new package was still untracked, so a commit of tracked files only would delete `imports.py` without adding the package. Committed with `git add -A` and checked that the commit holds all six new files.
**Context**: CONSTRUCTION - R7 review

---

## R8 Split agents/reviewer.py
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `agents/reviewer.py` (458 lines) split into `reviewer.py` (113: build check, automatic import fixes, judging the last round), `fixer.py` (278: the Fixer agent) and `fix_judging.py` (94: `judge_fix`, outcome text, undo). `graph.py` imports `fixer_node` from `fixer`; `test_builder.py` imports `judge_fix` from `fix_judging`. Code moved only: an AST comparison of every top-level definition shows none missing, added or changed, apart from two helpers now used across modules (`_outcome` → `describe_outcome`, `_undo` → `undo_round`). ruff, mypy, 190 tests pass.
**Context**: CONSTRUCTION - R8 (US-7.1)

---
## R8 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R8 review

---

## R9 Agents cleanup
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `coder.py`: `coder_node` (≈170 lines with nested closures) became short parts: `request_brief` (what the run is for), `file_prompt` (one file's prompt), `remove_unused_files`, and a `_CoderRun` class holding the run's shared state with `generate`, `write_file`, `_new_content` (diff or full file), `_save` (write, event, per-file commit) and `commit_leftovers`. `architect.py`: `architect_node` (≈110 lines) split into `_request_context`, `_valid_files` and `parse_plan`; `_ensure_app` lost an unused argument. Behaviour unchanged (the empty-edit condition was rewritten into its equivalent form). New `test_architect.py` (7 tests) for `parse_plan`. `scripts/check.sh` passes, 197 tests.
**Context**: CONSTRUCTION - R9 (US-7.1)

---
## R9 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R9 review

---

## R10 API cleanup
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `api/chat.py`: the per-event logging (≈40 lines inside `_execute`) moved to `api/run_log.py` as `RunLog` (same logger, `forge.agents`, same lines); `ProjectRun.record` keeps the partial reply and timeline; `_save_request`, `_failure_reply` and `_save_reply` pulled out of `_execute` (≈110 → ≈45 lines). `api/projects.py`: the delete-with-retry loop became `_delete_rows`; section headings; `touch_project` documented. No behaviour change. New `test_run_log.py` (4). `scripts/check.sh` passes, 201 tests, 93%.
**Context**: CONSTRUCTION - R10 (US-7.1)

---
## R10 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 1 issue, fixed here: `_delete_rows` read `project.id` after the rollback, when the instance is expired; if another request had deleted the project meanwhile, that refresh raised ObjectDeletedError (a 500) instead of the 404 from `_get_project`. The id is now read once before the loop, as the old code used the plain string. `scripts/check.sh` passes.
**Context**: CONSTRUCTION - R10 review

---

## R11 LLM layer cleanup
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `llm/parsing.py` (298 lines) became the package `llm/parsing/`: `cleanup.py`, `files.py`, `edits.py`, `streaming.py`, `json_output.py`; `__init__.py` re-exports the same public API, so no caller changed. The old `_add_imports` alias is gone (no users); `_clean_path` became `clean_path` (shared by two modules). AST comparison: nothing else missing, added or changed. Then one readability change: the bracket scanner in `extract_json` became `_first_balanced`; old and new `extract_json` give the same result on 7 sample inputs, and 3 new tests cover strings with brackets, bare arrays and the object-to-array fallback. `scripts/check.sh` passes, 204 tests.
**Context**: CONSTRUCTION - R11 (US-7.1)

---
## R11 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R11 review

---

---
## R12 Error handling
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Reviewed the 8 broad `except` blocks in `backend/app`. Narrowed 4: `router.project_is_fresh` catches `(OSError, ValueError)` (a missing or unreadable `App.tsx`); `chat._read_mode` catches `SQLAlchemyError` (its test now raises a real `OperationalError`); the two model-server lookups in `providers.list_available_models` catch `_SERVER_DOWN` (HTTP errors, a non-JSON body, JSON of another shape). Kept 4 broad, each with a comment saying why: `chat.broadcast` (a closed socket raises different errors; one bad client must not stop the run; now logged at debug), `chat._execute` (any failure must still end the run with a saved reply and a `done` event; logged with its traceback), `settings.post_test_model` (shows any provider error to the user; now logged), and `common.run_llm`'s `BaseException` (logs the partial output, then re-raises). New tests: a model server that answers with non-JSON or a list; a project with no `App.tsx` counts as fresh. `scripts/check.sh` passes, 206 tests.
**Context**: CONSTRUCTION - R12 (US-7.1)

---
## R12 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 3 issues, all fixed. (1) `_SERVER_DOWN` missed `httpx.InvalidURL` and the `ExceptionGroup` httpx raises for a bad port, so a mistyped server URL in Settings made the whole model list a 500: the two lookups are broad again, with a comment; new test with both bad URLs. (2) `_read_mode` narrowed to `SQLAlchemyError` broke its promise that the run always starts (it runs outside the run's error handling): broad again, with a comment, still logged with its traceback. (3) Older bug: a cancelled `_git` waited for git without reading its output, so git with more than a pipe's worth of output (64 KB) never exited: it now keeps reading under `asyncio.shield(proc.communicate())`; new test that times out on the old code and passes now. So R12 narrowed 2 of the 8 and documented 6. `scripts/check.sh` passes, 208 tests.
**Context**: CONSTRUCTION - R12 review

---
## R13 Run id
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Every run gets an 8-character id in `start_run`, before its task exists, so a client that connects at once already gets it in `run_state`. A second context variable, `current_run`, sits next to `current_project`, and every log line now starts `[<project> <run>]` (`[- -]` outside a run). The `run_started` event carries `run_id` and opens the run's stored timeline, so saved replies keep their id; `done` and `run_state` carry it too. The timeline shows "run <id>" (header of a saved run, top of a live one) with a tooltip pointing to `backend/logs/forge.log`; the chat's "Starting agents…" line now waits for the first agent step, since the timeline is no longer empty at the start. A `run_started` seen both in `run_state` and as an event is kept once. Tests: log line format, a new id per run, the id in `run_started`/`done`/the stored timeline/`run_state`; frontend `runIdOf` and the de-duplication. `scripts/check.sh` passes, 209 backend and 28 frontend tests.
**Context**: CONSTRUCTION - R13 (US-7.1)

---
## R13 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 1 issue, fixed here: a run that failed or was stopped before its first agent step (saved timeline `[run_started, error]`) drew nothing, so the run id was missing exactly where it is most needed. The timeline now shows "run <id>" on its own when a saved run has no steps; live, the chat keeps its "Starting agents…" line. There is no component-render test setup (Vitest runs without a DOM), so this is covered by the manual check in R19. `scripts/check.sh` passes.
**Context**: CONSTRUCTION - R13 review

---
## R14 Frontend components
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `CodeView.tsx` (348 lines) is now a 41-line layout over `components/code/`: `FileTree.tsx` (tree items), `fileTree.ts` (`buildTree`, pure), `useOpenFile.ts` (the selected file's text, the dirty flag, the reload on rewrite, Save with the on-disk check, and opening another file with the discard prompt), `FileEditor.tsx` (header, Save, Ctrl+S, Monaco), `LiveEditor.tsx` (typing replay) and `HistoryPanel.tsx`; `languages.ts` holds the language map and the editor options both editors shared. `AgentTimeline.tsx` (234 lines) is now a 70-line shell over `components/timeline/`: `steps.ts` (`Step`, `buildSteps`, `runIdOf`) and `StepRow.tsx` (split into `FileList`, `ErrorList`, `Notes`). Code moved unchanged apart from those extractions; behaviour is the same (same editor options, same prompts, same effects and dependencies). New tests: `buildTree` order and nesting, `languageOf`; the timeline test moved to `timeline/steps.test.ts`. `scripts/check.sh` and `npm run build` pass, 30 frontend tests.
**Context**: CONSTRUCTION - R14 (US-7.1)

---
## R14 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R14 review

---
## R15 Unused code
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Added vulture (backend dev dependency, `[tool.vulture]` in `pyproject.toml`) and knip (frontend dev dependency, `npm run unused`), both in `scripts/check.sh`. Vulture's 42 first findings were all false positives: FastAPI routes, pytest fixtures and pydantic validators (ignored by decorator), graph state keys read as `state["..."]`, the per-agent settings read with `getattr`, and database columns sent by the API (listed in `backend/vulture_whitelist.py`, each group saying where it is used; ruff's B018 is off for that file only). Two test findings were real and fixed: the fake `sleep` ignores its argument (`_seconds`), and three tests that took the `with_key` fixture without reading it now use `@pytest.mark.usefixtures`. Knip found one unused export: `SpecChange` in `lib/api.ts` is only used in that file, so it is no longer exported. Nothing else was unused (no files, functions or dependencies to remove). Both checks were tested with planted unused code: vulture exit 3, knip exit 1. `scripts/check.sh` passes.
**Context**: CONSTRUCTION - R15 (US-7.1)

---
## R15 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R15 review

---
## R16 Backend readability pass
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Went through the 25 backend files no earlier task covered (the five empty `__init__.py` files needed nothing). Long functions split: `run_llm` (`_warn_if_prompt_too_long`, `_chunk_text`, one `label` instead of `agent` + `where` in every log call: the log lines read the same), `router_node` (`_classify`), `responder_node` (`_answer_question`, `_report_build`), `PreviewManager.start` (`_launch_vite`), `parse_tsc` (`_explains_last_error`), `format_errors` (`_file_lines`, `_error_line`), `log_entries` (`_parse_log`), `file_commit_message` (`_file_kind` instead of a four-level conditional expression), `get_chat_model` (`_ollama`, `_openai_compatible`, `_anthropic`). Names: `_conf` → `_configurable`, `_ProjectFilter` → `_RunFilter` (it adds the run id too), one-letter `s`/`d`/`g`/`pid` spelled out, the graph's recursion limit is a named constant with its reason. Banner comments removed (`workspace.py`, `db.py`); docstrings added where the why was missing (module docstrings for `state`, `db`, `config`, `main`, `models`, the settings API). Dead code removed: `Workspace.write(allow_protected=...)` was only ever passed by a test, so the parameter and that test line are gone. `scripts/check.sh` passes, 209 tests, 93% coverage.
**Context**: CONSTRUCTION - R16 (US-7.1)

---
## R16 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 1 issue, older than this task, fixed here: `Workspace.write` checked the protected names (`package.json`, `package-lock.json`) on the raw path, but `resolve` strips spaces and turns backslashes into slashes afterwards, so "package.json " or " package.json" got past the check and overwrote the real package.json (from an agent's file tag or the file API). The check now runs on the resolved path. `test_protected_files` covers five variants and checks the file is unchanged; two of them fail on the old code. `scripts/check.sh` passes, 213 tests.
**Context**: CONSTRUCTION - R16 review

---
## R17 Frontend and template readability pass
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `Project.tsx` (234 → 103 lines): the human imitation setting moved to `lib/useHumanImitation.ts`, the tab-following logic to `lib/useFollowAgents.ts`, the first-prompt capture to `lib/useInitialPrompt.ts`, the toggle to `components/project/HumanImitationToggle.tsx` and the header buttons to `components/project/buttons.tsx`; the hooks hold the same effects as before. `Settings.tsx` (248 → 170): the per-agent card is `components/settings/AgentModelCard.tsx` (with `TestStatus` and `splitSpec`). `Home.tsx`: `ProjectCard` and `localTime` (why a zone is added to SQLite timestamps). `PreviewFrame.tsx`: `usePreview` moved to `lib/usePreview.ts`; the waiting/failed screen is `PreviewPlaceholder`. `ChatPanel.tsx`: the input is `MessageBox`. `useTypewriter.ts`: `sL`/`tL`/`k`/`l`/`p`/`s` spelled out (`shownLines`, `targetEnd`, `prefix`…), the existing `typeStep` tests unchanged and passing. `api.ts`: `req` → `request`, with a docstring. `vite.config.ts`: what FORGE_BACKEND is. `Logo`, `SpecView`, `store.ts`, `main.tsx`, `index.css`, `index.html` needed nothing. Template: a Biome check (`npm run check:template`, in `scripts/check.sh` and its `--fix`) with its config in `backend/templates/biome.json`, outside the template so generated apps don't get it; it found the template's `main.tsx` non-null assertion (now a null check, as in Forge's own) and unsorted imports in its `vite.config.ts`. No component tests: Vitest runs without a DOM; the moved hooks are covered by the manual checks in R19. `scripts/check.sh` (10 checks) and `npm run build` pass.
**Context**: CONSTRUCTION - R17 (US-7.1)

---
## R17 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R17 review

---
## R18 Tests readability pass
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: `test_graph.py` (694 lines) became `tests/pipeline/`: `fakes.py` (the plan, `models`, `run`, `CapturingChat`, `FailingCoder`, `commit_log`), `conftest.py` (`ws`, `fake_runtime`), and one file per subject: `test_pipeline_flow.py`, `test_fix_loop.py`, `test_coder_runs.py`, `test_pipeline_commits.py`; its git tests went to a new `test_history.py`. `test_imports.py` (550) became `tests/imports/`, one file per module of `runtime/imports` with the MyBank snippets and error builders in `samples.py`. Misplaced tests moved to the file of the code they test: tsc/vite parsing to `test_builder.py`, file ordering to `test_architect.py`, the port check to `test_preview.py`, the commit test to `test_history.py`, the diff-fallback run to `tests/pipeline/test_coder_runs.py` (now using the shared fakes instead of its own copies); `tests/support.py` holds `needs_git` and the App.tsx sample both `test_edits.py` and the pipeline use. Tests moved with an AST block extractor, bodies unchanged except: `run()` gained `project_context`, so the app-context test uses it instead of its own emit loop; the routing test was two scenarios and is now two tests. 19 tests renamed to say the behaviour (`test_new_app_flow` → `test_a_new_app_goes_through_every_agent`, `test_parse_tsc` → `test_tsc_errors_give_file_line_and_code`…); imports inside test bodies moved to the top, except `app.main` in `test_app_setup.py` (importing it sets up logging; commented); one banner comment replaced. Old and new test names compared: nothing lost. The frontend tests already read well (behaviour-named `it` blocks). Coverage list: the two old files replaced by the new ones; every entry is now ticked. `scripts/check.sh` passes, 214 backend tests (213 + the split routing test), 30 frontend.
**Context**: CONSTRUCTION - R18 (US-7.1)

---
## R18 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found no issues.
**Context**: CONSTRUCTION - R18 review

---
## R19 Close US-7.1
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "next"
**AI Response**: Every file in the coverage list is ticked (checked by grep: no open entry). README: a "Debugging Forge" section (the run id in the timeline and on every log line, `grep <run id> backend/logs/forge.log`, what forge.log holds, `LOG_LLM_IO` and `LOG_LEVEL`, a generated app's git history, the preview's output, the Spec tab, replaying a build), an updated project layout and test summary. New `backend/scripts/replay_build.py` (`uv run python -m scripts.replay_build <project id> [<commit>]`): exports a commit to a scratch folder, runs the real tsc/vite build and the Reviewer's automatic import fixes, prints each step; on MyBank's first build (`76ca1e5`) it gives the numbers recorded in the import-contracts cycle (11 errors, 6 automatic fixes, 4 left, 1.3 s) and leaves the project untouched; added to vulture's paths. Reverse-engineering docs: code-structure (models, logging, live, chat, the script, the Project page's hooks, a "Checks and tests" section), component inventory and unit map (updated in R17/R18). NFR-12, 16, 17, 19, 20 ✅ (all US-7.1 NFRs done). `scripts/check.sh` passes.

Left for the user, in the browser (Claude cannot run it):
1. New app with human imitation on: the code tab follows the typing, one commit per file in History, the page goes back to the preview when the typing has finished.
2. The same with it off: no typing, the tab stays put, one "Build: …" commit (and one "Fix build errors (round N)" per round).
3. An edit and a question; the preview reloads after the edit.
4. The timeline shows "run <id>" on each reply (also for a run stopped before its first step); `grep <id> backend/logs/forge.log` gives that run's lines.
5. During a build the editor is read-only; after it, edit a file the agents rewrote and Save: it asks before overwriting.
6. Switch projects during or after a run: the new page starts fresh (tab, mode).
7. Stop during a fix round: the run ends as "Stopped", the files written so far are committed.
**Context**: CONSTRUCTION - R19 (US-7.1)

---
## R19 code review
**Timestamp**: 2026-12-15T00:00:00Z
**AI Response**: The code-review subagent found 2 issues in `scripts/replay_build.py`, both fixed: (1) a build that fails with no output gives an error with an empty message, and printing its first line raised IndexError before anything was reported; it now takes the first line with `partition`, checked with an empty and a two-line message. (2) A `node_modules` from an install that was cut off passed the check; the script now looks for `node_modules/.package-lock.json`, which npm writes last (the same check as the preview manager). The MyBank replay gives the same result. `scripts/check.sh` passes.
**Context**: CONSTRUCTION - R19 review

---
## CLAUDE.md setup
**Timestamp**: 2026-12-15T00:00:00Z
**User Input**: "set up CLAUDE.md and all its related files"
**AI Response**: Added `CLAUDE.md` (commands incl. single tests and the build replay, the run/event architecture, the run config, human imitation, plain-text agent formats, autofix before the Fixer, workspaces and the template, settings precedence, debugging, conventions, and the repo's AI-DLC task workflow), plus `backend/CLAUDE.md` (agent node contract, prompts and `str.format`, Coder levels and Fixer limits, shielded commits, `runtime/imports` rules, keeping event types in step with the frontend, test isolation and the pipeline fakes) and `frontend/CLAUDE.md` (how events reach the screen through `useChat`, `chatEvents` and the store, the Project page hooks, the read-only editor and Save check, Biome/knip/Vitest limits). Claims checked against the code (prompt formatting, Coder parallelism, Fixer limits, shielded commits, test fixtures). No Cursor, Copilot, Codex or Gemini config in the repo. Documentation only: no code change, so no code review.
**Context**: Repository guidance for Claude Code
