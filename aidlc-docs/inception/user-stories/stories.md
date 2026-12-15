# User Stories (As-Built Baseline)

Status: ✅ implemented · ⬜ backlog

## Epic E1 Build an app from a description
**US-1.1 ✅** As a Maker, I want to type an app idea on the home page and get a project, so that I can start building immediately.
- AC: A project is created with a name from my prompt; I land on the project page and the prompt is sent once (not again on reload).

**US-1.2 ✅** As a Maker, I want the agents to plan, code, build and fix the app without my help, so that I get a working preview.
- AC: The timeline shows Router, Planner, Architect, Coder, Reviewer (and Fixer if needed), Responder.
- AC: The build passes or I get a reply explaining the remaining errors after at most `MAX_FIX_ROUNDS` rounds.
- AC: A fix round that makes the build worse is undone and reported as a warning.

**US-1.3 ✅** As a Maker, I want my exact details (names, amounts, mock data) honoured, so that the app matches what I asked for.
- AC: Coder receives both the spec and the original request.

## Epic E2 Iterate by chatting
**US-2.1 ✅** As a Maker, I want follow-up messages to change only what's needed, so that my app isn't rewritten each time.
- AC: Existing files are edited with SEARCH/REPLACE diffs; whole-file rewrite only if a diff fails.

**US-2.2 ✅** As a Maker, I want edits to respect what the app is, so that "add mock data" fits a banking app rather than a to-do app.
- AC: Edits receive the stored spec and recent change requests.

**US-2.3 ✅** As a Maker, I want to ask questions about my app without changing files.

**US-2.4 ✅** As a Maker, I want to stop a run that's going the wrong way.

## Epic E3 Watch and inspect
**US-3.1 ✅** As a Maker, I want to watch code being typed live, and turn it off if I prefer.
**US-3.2 ✅** As a Maker, I want to see each change as a git commit with a readable message.
**US-3.3 ✅** As a Maker, I want to reload the page during a build and still see it progress.
**US-3.4 ✅** As a Maker, I want to view and hand-edit files in a code editor.
**US-3.5 ✅** As a Maker, I want to see the app's spec and the list of changes made since.
**US-3.6 ✅** As a Maker, I want to preview the app in desktop and mobile widths and open it in a new tab.
**US-3.7 ⬜** As a Maker, I want to roll back to a previous commit with one click.

## Epic E4 Configure models
**US-4.1 ✅** As a Tinkerer-Engineer, I want to pick a model per agent, so that cheap models do routing and strong models do coding.
**US-4.2 ✅** As a Tinkerer-Engineer, I want to list available models and test one, so that I know my servers are reachable.
**US-4.3 ✅** As a Tinkerer-Engineer, I want clear errors and logs when a model server is down or a run fails.

## Epic E5 Richer generated apps (backlog)
**US-5.1 ⬜** As a Maker, I want generated apps to have a backend (login, shared data), so that apps like a banking demo behave realistically.
- Note: three options identified (fake API layer / Node API in project / separate backend); not yet chosen.

## Epic E6 Human imitation on/off
**US-6.1 ✅ Toggle human imitation for code generation and fixing**
As a Maker, I want to switch the agents' "human imitation" on or off, so that I can choose between watching code being written like a person would and getting the result as fast as possible.

"Human imitation" today means:
- **Live typing:** `file_start` / `file_stream` events from `agents/live.py`, animated by `frontend/src/lib/useTypewriter.ts`, with the caret jumping to each SEARCH/REPLACE edit.
- **Per-file commits:** one commit per file, with human-style messages, for the Coder (`history.file_commit_message`) and the Fixer ("Fix <name>: <error>"). "Fix imports", fix-round reverts and "Remove files that are no longer used" are already one commit each.
- **Human code style:** the shared rules in `agents/prompts/style.md`, added to the Coder and Fixer prompts.

Today's "Watch agents code" checkbox (`Project.tsx`, `followAgents`) only controls whether the UI switches to the Code tab; the typing still happens.

Decisions (2026-12-15, `inception/requirements/human-imitation-questions.md`):
- **Scope:** per project; a change during a build applies from the next run.
- **One toggle:** "Human imitation" replaces the "Watch agents code" checkbox.
- **What "off" keeps:** the `style.md` code-style rules stay in the prompts either way, so generated code stays human-readable; edits stay small SEARCH/REPLACE diffs, just not animated.

Acceptance criteria:
- **The toggle:** a "Human imitation" toggle on the project page replaces "Watch agents code". It is on by default and saved per project, so it survives a page reload.
- **When it applies:** to code generation (Coder) and fixing (Fixer). Automatic import fixes are the same in both modes: they never type live and already make one "Fix imports" commit.
- **Mid-build changes:** changing the toggle while a build runs applies from the next message. The current run keeps its mode, and the UI follows the running build's mode (sent with `run_started`, and again to clients that reconnect), not the saved toggle, until that build ends.
- **On:** today's behaviour: code is typed live, the Code tab follows the agents, and there is one human-style commit per file.
- **Off:**
  - The backend sends no `file_start` / `file_stream` typing events. The page stays on the current tab and the selected file. The file tree updates, and the open file reloads when it is rewritten (unless it has unsaved hand edits), as it does today after a run.
  - Commits are grouped instead of one per file:
    - one for the coder's work ("Build: <request>" or "Edit: <request>"),
    - one per fix round ("Fix build errors (round N)"), so a fix round that is undone can still be reverted on its own,
    - and "Fix imports", reverts and "Remove files that are no longer used" stay as they are, in both modes.
  - Prompts, diffs, the build check and the fix loop are unchanged, so the generated code is the same quality.
- **Both modes:** the timeline shows every agent step, file written and build result.
- **Tests:**
  - Backend: both modes, checking the typing events emitted and the number of commits.
  - API: the setting is saved and read per project.

Units: U1 (coder, fixer, live.py, prompts), U3 (history commits), U4 (setting storage/API), U5 (toggle, editor).

## Epic E7 Maintainable Forge codebase (backlog)
**US-7.1 ⬜ Refactor Forge so its code reads like a team's hand-written code**
As a Tinkerer-Engineer who maintains Forge, I want the whole application refactored so that it is easy to read, easy to change and easy to debug, written the way an experienced developer would write it, so that I (and the agents) can work on it safely without first reverse-engineering it.

Acceptance criteria:
- **No behaviour change:** all backend tests pass before and after each step (112 today), and the app works end to end (new app, edit, question, preview, history).
- **Readable structure:**
  - One responsibility per module. For example, `agents/reviewer.py` (352 lines) splits into reviewer, fixer and fix-judging modules, and `runtime/imports.py` (535 lines) into export analysis, import parsing and autofix rules.
  - Functions short enough to read at once, with clear, specific names.
  - No unused code.
- **Consistent style, checked automatically:**
  - Python formatting/linting (e.g. ruff) and TypeScript linting/formatting (e.g. ESLint + Prettier) are configured in the repo.
  - One command runs them, and the codebase passes cleanly.
  - Comments explain *why*, not *what*, the same rules Forge asks of generated code in `prompts/style.md`.
- **Typed:** Python type hints checked by a type checker (e.g. mypy or pyright) on `backend/app`; the frontend stays on strict `tsc`.
- **Debuggable:**
  - Each run has an id that appears in every log line and in the UI timeline, so one run can be followed through `forge.log` and `llm_io.log`.
  - Errors keep their cause (no broad `except` that hides it, unless commented).
  - A short "Debugging Forge" section in the README covers where logs are, how to turn on LLM I/O logging, and how to replay a build (as done for MyBank).
- **Tested where it was not:** the frontend gets tests for the parts with logic (`useChat` event handling, `store`, `useTypewriter`).
- **Every file:** the whole repository is covered, not only the largest modules: app code, tests, the starter template for generated apps and scripts (a coverage list in the task plan names each file and its task).
- **Documented:** `aidlc-docs/inception/reverse-engineering/` (code structure, component inventory) is updated to the new layout.

Notes:
- Too large for one cycle: split per unit in Workflow Planning, in this order: tooling (lint/format/type checking) → U3 runtime → U2 LLM layer → U1 agents → U4 API → U5 web UI. Each unit is its own task with a stop for review, as in `import-contracts`.
- Moving code between modules is done separately from changing behaviour, so each step is easy to review.

Units: all (U1–U5).
