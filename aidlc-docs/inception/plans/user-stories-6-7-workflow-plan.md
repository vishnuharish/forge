# Workflow Plan: US-6.1 and US-7.1

| Stage | Run? | Reason |
|---|---|---|
| User Stories | ✅ Done | Epics E6, E7 in `inception/user-stories/stories.md` |
| Requirements Analysis | ✅ Done | US-6.1 clarified (Q1–Q4); `user-stories-6-7-requirements.md` |
| Workflow Planning | ✅ This file | |
| Application Design | Skip | No new units. US-6.1 adds one table and one endpoint inside U4. US-7.1 changes module layout inside units; that layout is recorded in the reverse-engineering docs at R15. |
| Construction | Run | 22 small tasks, one commit each: `construction/plans/user-stories-6-7-tasks.md` |
| Build and Test | Run | Inside each task, and in H6 / R15 |

## Order and Rules
- **US-6.1 first:** it is smaller and already clarified, and the refactor then also covers its new code.
- **US-7.1:** tooling (R1–R6) before the module refactors (R7–R14), so every refactor is checked by lint, types and tests.
- **Every task:** checks pass → the code-review subagent reviews the uncommitted diff → fix its findings → one commit. If the subagent can't be started, ask the user to start it.
- **Moves separate from changes:** a task that moves code does not also change behaviour (NFR-12).

## Risks
| Risk | Mitigation |
|---|---|
| Adding a column to an existing table breaks existing databases (`create_all` does not migrate) | The setting gets its own table |
| `ruff format` / Prettier make a large diff that hides real changes | Formatting is its own mechanical commit (R2, inside R4) |
| Type checker finds many errors | Fix in R3; anything that needs a design change is noted and deferred, not hidden with `# type: ignore` without a reason |
| A refactor changes behaviour unnoticed | 112+ tests, plus new frontend tests before the frontend refactor (R5 before R14) |
