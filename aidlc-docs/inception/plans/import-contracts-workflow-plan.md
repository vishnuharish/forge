# Workflow Plan: `import-contracts`

| Stage | Run? | Reason |
|---|---|---|
| Reverse Engineering | Skip | Baseline from 2026-12-14 is current |
| Requirements Analysis | ✅ Done | `inception/requirements/import-contracts-*.md` |
| User Stories | Skip | Internal quality change; the user-facing behaviour is unchanged (US-1.2 just succeeds more often) |
| Workflow Planning | ✅ This file | |
| Application Design | Skip | The new module `runtime/imports.py` fits in U3; no new components or interfaces between units |
| Units Generation | Skip | Uses the existing U1 and U3 |
| Construction | Run | As small tasks, one at a time: `construction/plans/import-contracts-tasks.md` |
| Build and Test | Run | Task T8 |

## Execution Rules
- Tasks run in order, T1 → T8. Each task changes code, adds tests, runs the full `uv run pytest`, ticks the checklist and logs to `audit.md`.
- After each task: stop, report, and wait for the user's go-ahead.
- Commit only when the user asks.

## Risks
| Risk | Mitigation |
|---|---|
| An automatic fix makes the code worse | Only rules where there is exactly one answer; the build is re-checked afterwards; every change is committed, so it can be reverted |
| Regex-based export parsing misses unusual syntax | A miss only means no fix, never a wrong one; the LLM fixer still runs |
| Larger prompts slow down CPU runs | Manifest lines are compact (NFR-11) |
