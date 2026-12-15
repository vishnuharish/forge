# AI-DLC State Tracking

## Project Information
- **Project**: Forge, a multi-agent AI app builder
- **Project Type**: Brownfield (working MVP, initial commit `e4f7275`)
- **Start Date**: 2026-12-14
- **Last Cycle**: `import-contracts` (fix coder/fixer cross-file mismatches), complete 2026-12-15
- **Current Phase**: Between cycles
- **Current Stage**: Waiting for the next feature request

## Workspace State
- **Existing Code**: Yes
- **Reverse Engineering Needed**: Done (2026-12-14)
- **Workspace Root**: `/` (repo root): `backend/` (Python/FastAPI/LangGraph), `frontend/` (React/Vite)

## Code Location Rules
- **Application code**: `backend/app/`, `frontend/src/`, `backend/templates/` (never in `aidlc-docs/`)
- **Tests**: `backend/tests/`
- **Documentation only**: `aidlc-docs/`

## Stage Progress

### INCEPTION PHASE
- [x] Workspace Detection
- [x] Reverse Engineering → `inception/reverse-engineering/`
- [x] Requirements Analysis → `inception/requirements/requirements.md`
- [x] User Stories → `inception/user-stories/`
- [x] Workflow Planning → this file
- [x] Application Design → `inception/application-design/`
- [x] Units Generation → `inception/application-design/unit-of-work.md`

### CONSTRUCTION PHASE (baseline: all units already built in MVP)
| Unit | Functional Design | NFR | Code | Status |
|---|---|---|---|---|
| U1 Agent Pipeline | as-built | as-built | `backend/app/agents/` | Complete |
| U2 LLM Provider & Parsing | as-built | as-built | `backend/app/llm/` | Complete |
| U3 Project Runtime | as-built | as-built | `backend/app/runtime/` | Complete |
| U4 API & Persistence | as-built | as-built | `backend/app/api/`, `db.py`, `models.py` | Complete |
| U5 Web UI | as-built | as-built | `frontend/src/` | Complete |
- [x] Build and Test → `construction/build-and-test/build-and-test-instructions.md`

### OPERATIONS PHASE
- [ ] Placeholder (local-only tool; no deployment pipeline)

## Cycle `import-contracts` (started 2026-12-14)
- [x] Requirements Analysis → `inception/requirements/import-contracts-questions.md`, `import-contracts-requirements.md`
- [x] Workflow Planning → `inception/plans/import-contracts-workflow-plan.md`
- [x] Construction (tasks T1–T8, one at a time) → `construction/plans/import-contracts-tasks.md`
- [x] Build and Test (T8): 112 tests; MyBank replay 11 → 4 errors with no model call

## Backlog (candidate next cycles)
| Item | Source | Status |
|---|---|---|
| Backend generation for generated apps (3 options: fake API layer / Node API in project / separate backend) | User discussion 2026-12-13 | Planned, **option not chosen** |
| One-click rollback to a previous commit | README limitations | Not started |
| Container sandbox for generated apps | README limitations | Not started |
| Frontend tests | Code quality assessment | Not started |
| Tool-calling fixer (read files, run tsc) for when the fixer runs on Claude | `import-contracts` Q2 | Backlog |

## Next Step
Start a new cycle from the backlog or a new request. Worth trying first: rebuild MyBank on the local model and compare fixer rounds with the 2026-12-13 run.
