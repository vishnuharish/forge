# Requirements: `import-contracts`

## Intent Analysis
- **Request**: "Will adding tools improve the coder and fixer agents, or how can we fix the coder and fixer code mismatch?"
- **Type**: Brownfield enhancement (agent quality)
- **Units touched**: U1 Agent Pipeline, U3 Project Runtime
- **Answers**: see `import-contracts-questions.md`

## Evidence
From `backend/logs/forge.log`, project `6ff6a2e7a41e` (MyBank, 2026-12-13). All agents ran `ollama:qwen2.5-coder:7b` on CPU.

| Observation | Value |
|---|---|
| Output speed | ~1.4–2.4 tok/s |
| Time before the first token | 330–875 s per call (prompt processing dominates) |
| Coder, 11 files | 7700 s (2 h 8 min) |
| One fixer round | 11–19 min |
| First build | 11 errors, all cross-file mismatches (below) |
| Fixer rounds 1–3 | 11 → 11 → 11 errors; a later run was stuck on 3 errors for 3 more rounds |

| Error | Count | Cause |
|---|---|---|
| TS2307 `Cannot find module '@/utils'` | 3 | Imports a file that was never planned |
| TS2304/TS2552 `Cannot find name 'Account' / 'Transaction' / 'Loan'` | 5 | Exported by `src/types.ts`, never imported |
| TS1361 `'useState' cannot be used as a value because it was imported using 'import type'` | 2 | Prompt rule "use `import type`" applied to hooks |
| TS2614 `has no exported member 'useLocalStorage'. Did you mean … import useLocalStorage from` | 1 | Named import of a default export |

### Why this cycle doesn't use model tool calling
Each tool call is another model turn that re-sends the whole prompt. Prompt processing is the slowest step on this hardware (5–15 min per call), and 7B models call tools unreliably. The errors above can be found and fixed by code in milliseconds, so the program runs the "tools", not the model. A tool-using fixer for Claude goes in the backlog.

## Functional Requirements
| ID | Requirement | Status |
|---|---|---|
| FR-7.1 | Before the LLM fixer runs, the reviewer fixes these import errors automatically, without an LLM and without using a fix round. It then re-checks the build, at most 2 passes. | ✅ |
| FR-7.1a | TS1361/TS1362: a value imported with `import type` is moved into a value import from the same module | ✅ |
| FR-7.1b | TS2304/TS2552: a missing React API gets `import { X } from "react"`. A name exported by exactly one project file gets an import, using `import type` for types and preferring `src/types.ts` | ✅ |
| FR-7.1c | TS2614/TS2613: a default import and a named import are swapped when the module exports the name the other way | ✅ |
| FR-7.1d | TS2307 for a local `@/` or relative spec: the spec is rewritten when one existing file exports every imported name | ✅ |
| FR-7.2 | Each coder call gets a manifest of the exports of the project files written so far, and is told to import only from planned or listed files | ✅ |
| FR-7.3 | The fixer gets the manifest, plus a note for each unresolved missing module: the names it must export and the files that import it, so the fixer can create it | ✅ |
| FR-7.4 | The coder prompt allows `import type` only for types and interfaces, never for hooks, components or functions | ✅ |

## Non-Functional Requirements
| ID | Category | Requirement | Status |
|---|---|---|---|
| NFR-10 | Safety / transparency | Automatic fixes never guess: when a name is ambiguous or unknown, nothing changes. Each automatic pass is committed as "Fix imports" and shown in the timeline (`file_written` + `status` events). | ✅ |
| NFR-11 | Performance | Prompts grow by at most ~300 tokens per coder or fixer call | ✅ |

## Out of Scope
- A tool-calling fixer (backlog; for Claude models)
- Changes to the Architect's planning
